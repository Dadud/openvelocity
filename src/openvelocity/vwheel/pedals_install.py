"""The install tool for real pedals against simulated ones, whose loader is the maker's own, out of the owner's file.

    python -m openvelocity.vwheel.pedals_install generated/openfw --pedals PEDALSFILE [--fault "power cut"] [--steps ours stock]

Simulation only: the tool has to find out everything over USB, as it will with real pedals.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import tempfile

from ..hid_linux import parse_descriptor
from ..identity import Usb
from ..installer import InstallError
from ..real_link import GOALS, PEDALS_UPDATE, PedalsLink, run, sentence
from ..updater_sim import BLOCK_DATA
from .pedals import APP, LOADER_IN_STOCK, loader_in
from .pedals_runs import Bench
from .world import MS

FAULTS = ("power cut", "app stops", "message lost", "answer lost")


class Stopped(Exception):
    """The app or its computer crashed. The tool must not be able to handle this."""


class PedalsBus:
    """The simulated pedals as Windows shows them: what they say about themselves, whole reports, and nothing else."""

    def __init__(self, bench: Bench):
        self.bench = bench
        self.out: list[bytes] = []
        self.faults: dict[int, str] = {}   # by the number of the report
        self.taken = 0

    def devices(self) -> list[tuple[Usb, str]]:
        computer = self.bench.computer
        if computer.ready_at is None:
            return []
        device, d = computer.descriptors["device"], parse_descriptor(computer.descriptors["report"])
        vendor, product, release = (int.from_bytes(device[at:at + 2], "little") for at in (8, 10, 12))
        usb = Usb(vendor, product, release, d["usage_page"], d["usage"], d["input_length"], d["output_length"], d["feature_length"])
        return [(usb, f"{usb.product:04x}")]

    def open(self, path: str, alone: bool) -> "PedalsBus":
        if path not in [p for _, p in self.devices()] or alone != (path == f"{PEDALS_UPDATE:04x}"):
            raise OSError("no such device")
        self.taken = len(self.bench.computer.reports)
        return self

    def write(self, report: bytes) -> None:
        b, fault = self.bench, self.faults.get(len(self.out))
        self.out.append(report)
        found = self.devices()
        if not found or len(report) != found[0][0].output_length:
            raise OSError("Windows doesn't take this")
        if fault == "message lost":
            return
        before = len(b.computer.reports)
        b.computer.outgoing.append(report)
        if not b.until(lambda: not b.computer.outgoing, 3000):
            b.computer.outgoing.clear()
            raise OSError("the device doesn't take it")
        if fault == "answer lost":
            b.until(lambda: len(b.computer.reports) > before, 6000)
            self.taken = len(b.computer.reports)
        if fault == "power cut":
            b.chip.power(False)
            b.run(100)
            raise OSError("the device is gone")
        if fault == "app stops":
            raise Stopped

    def read(self, seconds: float) -> bytes | None:
        reports = self.bench.computer.reports
        if not self.bench.until(lambda: len(reports) > self.taken, round(seconds * 1000) + 1):
            return None
        self.taken += 1
        return reports[self.taken - 1][1]

    def close(self) -> None:
        pass

    def hears(self, usb: Usb) -> bool:
        return True

    def tuner_is_open(self) -> bool:
        return False

    def feature(self, path: str, report: int, length: int) -> bytes | None:
        answer = self.bench.computer.request(0xA1, 1, 0x0300 | report, length=length)
        self.bench.until(lambda: answer, 2000)
        return answer[0] if answer else None

    def wait(self, seconds: float) -> None:
        self.bench.run(seconds * 1000)

    def now(self) -> float:
        return self.bench.world.now / (1000 * MS)


def plug_in_again(bench: Bench) -> None:
    bench.chip.power(False)
    bench.run(100)
    bench.chip.power()


def bench_with(program: bytes, stock: bytes) -> Bench:
    b = Bench(program, loader=loader_in(stock), start=False)
    b.chip.whole_start = True                     # the maker's loader decides, nothing assumed
    b.chip.pins = lambda port, pin: 1 if (port, pin) == ("B", 12) else None
    b.chip.power()
    return b


def rehearse(stock: bytes, ours: bytes, folder: Path, fault: str = "", say=print,
             steps: tuple[str, ...] = ("ours", "stock"), start: bytes | None = None) -> tuple[Bench, list[PedalsBus]]:
    b = bench_with(start or stock, stock)
    buses = []
    for action in steps:
        say(f"\nSTEP: {action}")
        bus = PedalsBus(b)
        buses.append(bus)
        wanted = ours if action == "ours" else stock
        bus.faults = {len(wanted) // BLOCK_DATA // 2: fault} if fault else {}
        for _ in range(3):
            try:
                if run(PedalsLink(bus, True, lambda text: say("  " + text)), action, ours, stock, folder / "pedals.json",
                       lambda _: sentence(GOALS[action], "pedals"), lambda text: say("  " + text.replace("\n", "\n  "))) == 0:
                    break
            except Stopped:
                say("  (the app stopped)")
            except InstallError as exc:
                say(f"  STOPPED: {exc}\n  (unplugging the pedals and plugging them in)")
                plug_in_again(b)
        at = APP - 0x08000000
        if action == "stock":  # by the time the tool says Done, its first start is over: loader rewritten, and that page emptied (EV-369)
            wanted = wanted[:LOADER_IN_STOCK] + b"\xff" * 0x800 + wanted[LOADER_IN_STOCK + 0x800:]
        if bytes(b.chip.flash[at:at + len(wanted)]) != wanted or (folder / "pedals.json").exists():
            raise RuntimeError(f"after the step {action} the simulated pedals don't hold that program")
    if bytes(b.chip.flash[:0x6000]) != loader_in(stock):
        raise RuntimeError("the loader changed")
    return b, buses


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--pedals", type=Path, required=True, help="the owner's private stock pedals file")
    parser.add_argument("--steps", nargs="+", choices=("look", "ours", "stock"), default=("ours", "stock"))
    parser.add_argument("--from-ours", action="store_true", help="start with pedals that run our program")
    parser.add_argument("--fault", choices=FAULTS, default="", help="what goes wrong halfway through each step")
    args = parser.parse_args(argv)
    print("SIMULATION. No real pedals are involved.")
    with tempfile.TemporaryDirectory() as folder:
        b, _ = rehearse(args.pedals.read_bytes(), (args.folder / "pedals.bin").read_bytes(), Path(folder), args.fault,
                        steps=tuple(args.steps), start=(args.folder / "pedals.bin").read_bytes() if args.from_ours else None)
    print(f"\nThese steps worked: {', '.join(args.steps)}. The pedals now say {b.says(1500, 1000, 1900)} for three pressed pedals.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
