"""The screen writer on the virtual wheel: our messages go through the owner's stock main program to a stand-in screen.

    python -m openvelocity.vwheel.screen_install PACKAGE.ovfw --archive DIR [--blocks N]

Stock's own program passes every message on, so its buffering is the real one. The screen behind it is a stand-in: that the real
one takes our files is not shown by this. All 92 blocks take half an hour; --blocks 2 tries the first two of each step.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

from .. import config, package
from ..installer import RUNNING, STOCK, load_stock
from ..screen_update import BLOCK, LENGTH, REPORT, Gate, ScreenError, Step, Writer
from .install import VirtualLink
from .scenarios import Lab
from .stock_runs import with_stock
from .wheel import MS, Wheel


class VirtualScreen:
    simulated = True

    def __init__(self, wheel: Wheel):
        self.wheel, self.faults = wheel, {}   # by the number of the message
        self.sent, self.heard = 0, len(wheel.computer.reports)

    def arm(self, step: Step, spare: int) -> None:
        self.gate = Gate(step, spare)

    def stock_runs(self) -> bool:
        seen = VirtualLink(self.wheel).look()
        return seen.state == RUNNING and seen.program == STOCK

    def send(self, packet: bytes) -> None:
        w, fault = self.wheel, self.faults.get(self.sent)
        self.sent += 1
        assert len(packet) == LENGTH
        self.gate.check(packet)
        if fault == "power cut":
            w.power(False).run(50)
        if not w.main.alive or w.computer.ready_at is None:
            raise ConnectionError("the wheel is gone")
        if fault == "message lost":
            return
        w.send(packet)
        if not w.until(lambda: not w.computer.outgoing, 1000):
            raise ConnectionError("the wheel doesn't take messages")

    def answer(self, seconds: float) -> bytes | None:
        w, end = self.wheel, self.wheel.world.now + round(seconds * 1000) * MS
        while True:
            new = w.computer.reports[self.heard:]
            for i, (_, data) in enumerate(new):
                if data[0] == REPORT:
                    self.heard += i + 1
                    return data
            self.heard += len(new)
            if w.world.now >= end:
                return None
            w.run(1)

    def back(self) -> bool:
        w = self.wheel
        w.until(lambda: w.computer.ready_at is None, 2000)
        if not w.until(lambda: w.computer.ready_at is not None, 8000):
            w.held.add("POWER")     # what the message asks of a person
            w.until(lambda: w.computer.ready_at is not None, 8000)
            w.held.discard("POWER")
        return w.computer.ready_at is not None


def stock_wheel(lab: Lab) -> Wheel:
    w = with_stock(lab).wheel()
    w.ready()
    w.run(200)
    return w


def holds(wheel: Wheel, step: Step) -> bool:
    """Whether every byte of this step is in the screen's memory, in its place."""
    return all(wheel.screen.blocks.get(step.first + i, b"")[:len(b)] == b for i, b in enumerate(step.blocks))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("package", type=Path)
    parser.add_argument("--archive")
    parser.add_argument("--blocks", type=int)
    args = parser.parse_args(argv)
    archive = Path(config.resolve_archive(args.archive))
    steps = package.read(args.package.read_bytes()).screen((archive / "firmware/14ShowFile.bin").read_bytes(),
                                                           (archive / "firmware/22_Config.bin").read_bytes())
    some = tuple(replace(s, blocks=s.blocks[:args.blocks]) for s in steps)
    w = stock_wheel(Lab(panel=b"", main=b"", stock=load_stock(archive).data))
    started = w.world.now
    writer = Writer(VirtualScreen(w), (some[0], some[1]), lambda text: print(text, flush=True))
    fine = True
    for number, step in enumerate(some):
        try:
            writer.write(number)
        except ScreenError as exc:
            print(f"STOPPED: {exc}")
            return 1
        fine &= holds(w, step)
        print(f"  {sum(map(len, step.blocks)):,} bytes in the screen's memory, {'the same as sent' if holds(w, step) else 'NOT WHAT WAS SENT'}"
              f", after {(w.world.now - started) / 1000 / MS:.0f} s on the wheel's clock", flush=True)
    extra = set(w.screen.blocks) - {writer.spare} - {s.first + i for s in some for i in range(len(s.blocks))}
    print(f"Written anywhere else: {'nothing' if not extra else sorted(extra)}. Simulation only. {BLOCK // 1024} KB a block.")
    return 0 if fine and not extra else 1


if __name__ == "__main__":
    raise SystemExit(main())
