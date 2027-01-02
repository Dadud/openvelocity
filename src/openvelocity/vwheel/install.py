"""The install and return tool against the whole virtual wheel: our compiled programs and a stand-in loader.

    python -m openvelocity.vwheel.install generated/openfw [--stock FILE] [--cut] [--report FILE]
    python -m openvelocity.vwheel.install generated/openfw --faults

`installer.SimulatedLink` knows what is on its wheel. Here the tool has to find out over USB, as it would
have to with a real one. Without the owner's stock file, "stock" is our own program behind stock's USB
number, which tests the tool and says nothing about the stock firmware.
"""
from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
import json
import math
from pathlib import Path
import tempfile

from ..hid_linux import parse_descriptor
from ..identity import REPORT_ID as IDENTITY, SIZE as IDENTITY_SIZE, STOCK_VENDOR, NotOurs, Usb, recognise, runs_stock
from .. import fwpatch
from ..installer import (GONE, MARK, OURS, RUNNING, STOCK, STOCK_VERSION, UNKNOWN, UPDATING, NO_ANSWERS, CHIPS, Installer, InstallError, Seen, chips_of)
from ..real_link import GOALS, PRESS, UPDATE_MODE_USB, RealLink, run, sentence
from ..settings import REPORT_ID as SETTINGS, SIZE as SETTINGS_SIZE
from ..thumb_sim import SimError
from ..updater_sim import BLOCK_DATA, ENTER_BOOT_PACKET, FINISH_PACKET, MAIN, RADIO, SLOTS, Loader, StockPackage
from .loader import describe
from .world import MS
from .scenarios import Lab, package, starts
from .stock_runs import with_stock
from .wheel import Wheel

ANSWER = 5000  # ms
FAULTS = ("power cut", "app stops", "message lost", "answer lost", "message damaged")


class Stopped(Exception):
    """The app or its computer crashed. The tool must not be able to handle this."""


class VirtualLink:
    """What a computer can see of the virtual wheel, and nothing else."""

    simulated = True

    def __init__(self, wheel: Wheel):
        self.wheel, self.sent = wheel, 0
        self.faults: dict[int, str] = {}   # what goes wrong with which packet

    def _until(self, done: Callable[[], object], limit_ms: int) -> bool:
        cpu = self.wheel.main.cpu
        first = cpu.steps
        try:  # a program that spins this long without a result is stuck (see `scenarios.starts`)
            self.wheel.until(lambda: done() or cpu.steps - first > 6_000_000, limit_ms)
            return bool(done())
        except SimError:  # a damaged program ran off. A computer only sees a wheel that says nothing
            return False

    def _ask(self, report: int, size: int) -> bytes | None:
        answer = self.wheel.computer.request(0xA1, 1, 0x0300 | report, length=size)
        self._until(lambda: answer, 2000)
        return answer[0] if answer else None

    def look(self) -> Seen:
        """Give the wheel time to show up, then ask only what any device may be asked, and ours by name."""
        w = self.wheel
        loader, computer = w.loader, w.computer
        self._until(lambda: w.main.state == "loader" and loader.visible or w.main.alive and computer.ready_at is not None, 3000)
        if w.main.state == "loader":
            return Seen(UPDATING if loader.visible else GONE)
        if not w.main.alive or computer.ready_at is None:
            return Seen(GONE)
        device = computer.descriptors["device"]
        try:
            d = parse_descriptor(computer.descriptors["report"])
        except ValueError:
            return Seen(RUNNING, UNKNOWN)
        usb = Usb(*(int.from_bytes(device[at:at + 2], "little") for at in (8, 10, 12)), d["usage_page"], d["usage"],
                  d["input_length"], d["output_length"], d["feature_length"])
        if runs_stock(usb):  # stock's version is its USB release number, as the Tuner reads it (EV-073)
            return Seen(RUNNING, STOCK, f"{usb.release >> 8:x}.{usb.release & 0xFF:02x}")
        try:
            ours = recognise(usb, lambda: self._ask(IDENTITY, IDENTITY_SIZE))
        except NotOurs:
            return Seen(RUNNING, UNKNOWN)
        return Seen(RUNNING, OURS, f"{ours.stock >> 8:x}.{ours.stock & 0xFF:02x}", str(ours))

    def enter(self) -> None:
        self.wheel.send(ENTER_BOOT_PACKET)
        self._until(lambda: self.wheel.main.state == "loader", 2000)

    def send(self, packet: bytes) -> bool:
        w, loader = self.wheel, self.wheel.loader
        if not self._until(lambda: w.main.state == "loader" and loader.visible and not loader.busy, ANSWER):
            raise ConnectionError("the wheel is gone")
        answers, fault = len(loader.answers), self.faults.get(self.sent)
        self.sent += 1
        if fault == "message damaged" and len(packet) == 64:
            packet = packet[:20] + bytes([packet[20] ^ 4]) + packet[21:]
        if fault == "message lost":
            w.run(ANSWER)
            return False
        loader.offer(packet)
        if fault == "power cut":
            w.run(0.5)
            w.power(False).run(50)
            raise ConnectionError("simulated power cut")
        if fault == "app stops":
            raise Stopped
        if packet == FINISH_PACKET:
            self._until(lambda: w.main.state != "loader", ANSWER)
            return True
        need = 2 if packet[1:] == bytes((MAIN + 1, 0)) else 1  # an erase gets two (EV-341)
        return self._until(lambda: len(loader.answers) >= answers + need, ANSWER) and fault != "answer lost"

    def arm(self, plan: list[bytes]) -> None:
        pass

    def settings(self) -> bytes | None:
        data = self._ask(SETTINGS, 1 + SETTINGS_SIZE)
        return data[1:] if data and len(data) == 1 + SETTINGS_SIZE else None

    def set_settings(self, data: bytes) -> bool:
        answer = self.wheel.computer.request(0x21, 9, 0x0300 | SETTINGS, bytes([SETTINGS]) + data)
        return self._until(lambda: answer, 2000) and answer[0] is not None


class VirtualBus:
    """The virtual wheel behind the connection that is made for a real one. Messages have the length Windows gives them."""

    def __init__(self, wheel: Wheel):
        self.wheel, self.link = wheel, VirtualLink(wheel)
        self.out: list[bytes] = []          # every report that left
        self.faults: dict[int, str] = {}    # by the number of the report
        self.answer: bytes | None = None    # in place of the loader's own
        self.taken = 0

    def devices(self) -> list[tuple[Usb, str]]:
        w = self.wheel
        if w.main.state == "loader":
            return [(UPDATE_MODE_USB, "loader")] if w.loader.visible else []
        if not w.main.alive or w.computer.ready_at is None:
            return []
        device, d = w.computer.descriptors["device"], parse_descriptor(w.computer.descriptors["report"])
        return [(Usb(*(int.from_bytes(device[at:at + 2], "little") for at in (8, 10, 12)), d["usage_page"], d["usage"],
                     d["input_length"], d["output_length"], d["feature_length"]), "program")]

    def open(self, path: str, alone: bool) -> "VirtualBus":
        if path not in [p for _, p in self.devices()] or alone != (path == "loader"):
            raise OSError("no such device")
        self.taken = len(self.wheel.loader.answers)
        return self

    def write(self, report: bytes) -> None:
        w, loader, fault = self.wheel, self.wheel.loader, self.faults.get(len(self.out))
        self.out.append(report)
        if w.main.state != "loader":
            w.send(report)
            w.run(20)
            return
        if len(report) != UPDATE_MODE_USB.output_length or not self.link._until(lambda: loader.visible and not loader.busy, 3000):
            raise OSError("Windows doesn't take this")
        if fault == "message lost":
            return
        loader.offer(report)
        if fault == "answer lost":
            self.link._until(lambda: not loader.busy, 3000)
            self.taken = len(loader.answers)
        if fault == "power cut":
            w.run(0.5)
            w.power(False).run(50)
            raise OSError("the device is gone")
        if fault == "app stops":
            raise Stopped

    def read(self, seconds: float) -> bytes | None:
        answers = self.wheel.loader.answers
        if not self.link._until(lambda: len(answers) > self.taken, math.ceil(seconds * 1000)):  # rounded down, the last bit of a wait never ends
            return None
        self.taken += 1
        return self.answer or answers[self.taken - 1]

    def close(self) -> None:
        pass

    def hears(self, usb: Usb) -> bool:
        return True

    def tuner_is_open(self) -> bool:
        return False

    def feature(self, path: str, report: int, length: int) -> bytes | None:
        return self.link._ask(report, length)

    def set_feature(self, path: str, data: bytes) -> bool:
        return self.link.set_settings(data[1:])

    def wait(self, seconds: float) -> None:
        self.link._until(lambda: False, round(seconds * 1000))

    def now(self) -> float:
        return self.wheel.world.now / (1000 * MS)


def rehearse(lab: Lab, folder: Path, fault: str = "", say=print, guess: Loader = Loader(),
             steps: tuple[str, ...] = ("stock", "ours", "stock"), chips: dict[str, bytes] | None = None) -> tuple[Wheel, list[VirtualBus]]:
    """The steps of docs/install-guide.md with the command made for a real wheel: stock over stock, ours, stock again."""
    start, stock = before(lab)
    w = start.wheel(loader=guess)
    w.ready()
    buses = []

    def told(text: str) -> None:
        say("  " + text)
        if PRESS in text:
            w.held.add("POWER")
            w.world.after(1000 * MS, lambda: w.held.discard("POWER"))

    for step in steps:
        say(f"\nSTEP: {step}")
        part, _, action = step.rpartition("-")
        ours = {name: (chips or {})[name] for name in chips_of(part)}    # a step for other chips writes our main program too
        bus = VirtualBus(w)
        buses.append(bus)
        size = (len(lab.main) if action == "ours" else len(stock.part(MAIN))) if not ours else (
            SLOTS[CHIPS[next(iter(ours))].tag])    # halfway: in the first chip's blocks
        bus.faults = {size // BLOCK_DATA // 2: fault} if fault else {}
        for _ in range(3):
            try:
                end = run(RealLink(bus, True, told), action, lab.main, stock, folder / "update.json",
                          lambda _: sentence(GOALS[action], part or "wheel"),
                          lambda text: say("  " + text.replace("\n", "\n  ")), ours)
                if end == 0:
                    break
            except Stopped:
                say("  (the app stopped)")
            except InstallError as exc:
                say(f"  STOPPED: {exc}")
                say(f"  (switching the wheel off and on: {switch_on(w)})")
        if ours:
            held = {"panel": w.panel.flash[0x10000:], "radio": w.loader.others[RADIO]}
            wanted = {name: data if action == "ours" else stock.part(CHIPS[name].tag) for name, data in ours.items()}
            if any(not held[name].startswith(data) for name, data in wanted.items()) or bytes(w.main.flash[0x10000:0x10000 + len(lab.main)]) != lab.main:
                raise RuntimeError(f"after the step {step} the simulated chips don't hold these programs")
            continue
        wanted = {"stock": stock.part(MAIN), "ours": lab.main}.get(action) or stock_with_mark(stock)
        if bytes(w.main.flash[0x10000:0x10000 + len(wanted)]) != wanted:
            raise RuntimeError(f"after the step {action} the simulated chip doesn't hold that program")
    return w, buses


def stock_with_mark(stock: StockPackage) -> bytes:
    return StockPackage(fwpatch.apply_patch(stock.data, MARK)[0]).part(MAIN)


def with_sum(program: bytes) -> bytes:
    """Our program with its last word made right again after a change."""
    total = 0x811C9DC5
    for i in range(0, len(program) - 4, 4):
        total = (total ^ int.from_bytes(program[i:i + 4], "little")) * 0x01000193 & 0xFFFFFFFF
    return program[:-4] + total.to_bytes(4, "little")


def pretend_stock(lab: Lab, release: int = 0x0192) -> StockPackage:
    """Our program behind stock's USB number, in place of the private file."""
    ours = (bytes.fromhex("0912 0100"), bytes.fromhex("f510 7770"))
    theirs = STOCK_VENDOR.to_bytes(2, "little") + bytes.fromhex("7770") + release.to_bytes(2, "little")
    at = lab.main.find(b"\x12\x01")
    while at >= 0 and lab.main[at + 8:at + 12] not in ours:
        at = lab.main.find(b"\x12\x01", at + 1)
    if at < 0:
        raise ValueError("no USB device descriptor in the main program")
    return package(lab.panel, with_sum(lab.main[:at + 8] + theirs + lab.main[at + 14:]))


def before(lab: Lab) -> tuple[Lab, StockPackage]:
    """A wheel that still runs stock: the owner's file if there is one, with stock's panel program, which the tool leaves alone."""
    if lab.stock is None:
        stock = pretend_stock(lab)
        return replace(lab, main=stock.part(MAIN)), stock
    stock = StockPackage(lab.stock)
    return with_stock(lab), stock


def switch_on(w: Wheel) -> str:
    """What the owner does after a power cut: off, on, and with View held if nothing comes."""
    for held in ((), ("VIEW",)):
        w.power(False).run(50)
        w.held |= set(held)
        end = starts(w)
        w.held -= {"VIEW"}
        if end != "dead":
            break
    return end


def play(lab: Lab, folder: Path, cut: bool = False, say=print, guess: Loader = Loader()) -> tuple[Wheel, VirtualLink, Installer]:
    """From stock to ours and back, picking up after whatever goes wrong."""
    start, stock = before(lab)
    w = start.wheel(loader=guess)
    w.ready()
    link = VirtualLink(w)
    tool = None
    for goal in (OURS, STOCK):
        say(f"\n{'Install OpenVelocity' if goal == OURS else 'Put stock back'}")
        tool = Installer(link, stock, lab.main, folder / "update.json", lambda text: say(f"  {text}"))
        link.faults = {link.sent + len(tool.plans[goal]) // 2: "power cut"} if cut else {}
        for _ in range(3):
            try:
                tool.install() if goal == OURS else tool.restore()
                break
            except InstallError as exc:
                tool.say(f"STOPPED: {exc}")
                if str(exc) == NO_ANSWERS:
                    return w, link, tool
                say(f"  (switching the wheel off and on: {switch_on(w)})")
        if link.look().program != goal:
            break
    assert tool is not None
    return w, link, tool


def rescue(lab: Lab, guess: Loader, fault: str, share: float) -> str:
    """Install with one fault, `share` of the way through, and then do only what the tool tells a person to do."""
    start, stock = before(lab)
    w = start.wheel(loader=guess)
    w.ready()
    link = VirtualLink(w)
    did: list[str] = []
    with tempfile.TemporaryDirectory() as folder:
        for _ in range(5):
            tool = Installer(link, stock, lab.main, Path(folder) / "update.json")
            if not did and not link.faults:
                link.faults = {round(share * (len(tool.plans[OURS]) - 1)): fault}
            try:
                tool.install()
                break
            except Stopped:
                did.append("run again")
                continue
            except InstallError as exc:
                held = "hold View" if "Hold only View" in str(exc) else ""
            w.power(False).run(50)
            w.held |= {"VIEW"} if held else set()
            starts(w)
            w.held -= {"VIEW"}
            did.append(held or "off and on")
        else:
            return "open the wheel"
    whole = w.main.flash[0x10000:].startswith(lab.main) and link.look().program == OURS
    return ("works" if whole else "WRONG PROGRAM") + (f", after: {', '.join(did)}" if did else "")


def _rescue(job: tuple[Lab, Loader, str, float]) -> str:
    return rescue(*job)


def sweep(lab: Lab) -> dict[tuple[str, float], dict[str, str]]:
    guesses = [Loader(keeps_note=note, buttons=buttons) for note in (True, False) for buttons in (True, False)]
    where = [(fault, share) for fault in FAULTS for share in {"power cut": (0.0, 0.004, 0.5, 1.0), "message damaged": (0.5,)}.get(
        fault, (0.5, 1.0))]
    jobs = [(lab, guess, *one) for one in where for guess in guesses]
    table: dict[tuple[str, float], dict[str, str]] = {one: {} for one in where}
    with ProcessPoolExecutor() as pool:
        for (_, guess, *one), end in zip(jobs, pool.map(_rescue, jobs)):
            table[one[0], one[1]][describe(guess)] = end
            print(f"{one[0]}, {one[1]:.1%} of the way, {describe(guess)}: {end}", flush=True)
    return table


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--stock", type=Path, help="the owner's private stock base file")
    parser.add_argument("--cut", action="store_true", help="cut the power halfway through each update")
    parser.add_argument("--silent", action="store_true", help="a loader that never answers")
    parser.add_argument("--faults", action="store_true", help="every fault at a few moments, for four guesses about the loader")
    parser.add_argument("--real-tool", action="store_true", help="the steps of the install guide, with the command for a real wheel")
    parser.add_argument("--steps", nargs="+", choices=(*GOALS, *(f"{p}-{g}" for p in ("panel", "radio", "chips") for g in ("ours", "stock"))),
                        default=("stock", "ours", "stock"), help="with --real-tool")
    parser.add_argument("--fault", choices=("power cut", "app stops", "message lost", "answer lost"), default="",
                        help="with --real-tool: what goes wrong halfway through each step")
    parser.add_argument("--report", type=Path, help="write the report someone would send when asking for help")
    args = parser.parse_args(argv)
    lab = Lab((args.folder / "panel.bin").read_bytes(), (args.folder / "main.bin").read_bytes(),
              stock=args.stock.read_bytes() if args.stock else None)
    print("SIMULATION. No real wheel is involved.")
    if args.faults:
        table = sweep(lab)
        print("\nIn short")
        for (fault, share), ends in table.items():
            print(f"{fault}, {share:.1%} of the way")
            for end, count in Counter(ends.values()).items():
                print(f"    {end}" + ("" if count == len(ends) else ": " + "; ".join(g for g, e in ends.items() if e == end)))
        return int(any("WRONG" in end for ends in table.values() for end in ends.values()))
    if args.real_tool:
        with tempfile.TemporaryDirectory() as folder:
            w, _ = rehearse(lab, Path(folder), args.fault, steps=tuple(args.steps), chips={"panel": lab.panel, "radio": (args.folder / "radio.bin").read_bytes()})
            whole = not list(Path(folder).glob("update.json")) and VirtualLink(w).look().program == (
                STOCK if args.steps[-1] == "stock" else OURS)
        print(f"These steps worked, and the wheel says so: {', '.join(args.steps)}." if whole else "THE STEPS DID NOT FINISH.")
        return 0 if whole else 1
    if not args.stock:
        print("No stock file given: our own program plays the part of stock.")
    with tempfile.TemporaryDirectory() as folder:
        _, link, tool = play(lab, Path(folder), args.cut, guess=Loader(replies=not args.silent))
        back = link.look() == Seen(RUNNING, STOCK, STOCK_VERSION) and not tool.path.exists()
        print(json.dumps(tool.inspect(), indent=1))
        if args.report:
            tool.report(args.report)
    print("Ours was installed and stock is back." if back else "THE ROUND TRIP DID NOT FINISH.")
    return 0 if back else 1


if __name__ == "__main__":
    raise SystemExit(main())
