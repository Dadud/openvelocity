"""The install and return tool against the whole virtual wheel: our compiled programs and a stand-in loader.

    python -m openvelocity.vwheel.install generated/openfw [--stock FILE] [--cut] [--report FILE]

`installer.SimulatedLink` knows what is on its wheel. Here the tool has to find out over USB, as it would
have to with a real one. Without the owner's stock file, "stock" is our own program behind stock's USB
number, which tests the tool and says nothing about the stock firmware.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile

from ..identity import REPORT_ID as IDENTITY, SIZE as IDENTITY_SIZE, STOCK_VENDOR, NotOurs, Usb, recognise
from ..installer import (GONE, OURS, RUNNING, STOCK, STOCK_VERSION, UNKNOWN, UPDATING, Installer, InstallError, Seen)
from ..settings import REPORT_ID as SETTINGS, SIZE as SETTINGS_SIZE
from ..updater_sim import ENTER_BOOT_PACKET, FINISH_PACKET, MAIN, StockPackage
from .scenarios import Lab, package, starts
from .wheel import Wheel

ANSWER = 5000  # ms


class VirtualLink:
    """What a computer can see of the virtual wheel, and nothing else."""

    simulated = True

    def __init__(self, wheel: Wheel):
        self.wheel, self.sent = wheel, 0
        self.cut_at: int | None = None

    def _ask(self, report: int, size: int) -> bytes | None:
        answer = self.wheel.computer.request(0xA1, 1, 0x0300 | report, length=size)
        self.wheel.until(lambda: answer, 2000)
        return answer[0] if answer else None

    def look(self) -> Seen:
        """Give the wheel time to show up, then ask only what any device may be asked, and ours by name."""
        w = self.wheel
        loader, computer = w.loader, w.computer
        w.until(lambda: w.main.state == "loader" and loader.visible or w.main.alive and computer.ready_at is not None, 3000)
        if w.main.state == "loader":
            return Seen(UPDATING if loader.visible else GONE)
        if not w.main.alive or computer.ready_at is None:
            return Seen(GONE)
        device = computer.descriptors["device"]
        usb = Usb(*(int.from_bytes(device[at:at + 2], "little") for at in (8, 10, 12)), 1, 4, 57, 64, 1 + SETTINGS_SIZE)
        if usb.vendor == STOCK_VENDOR:  # a real one would also have to give its version (O-05)
            return Seen(RUNNING, STOCK, STOCK_VERSION)
        try:
            ours = recognise(usb, lambda: self._ask(IDENTITY, IDENTITY_SIZE))
        except NotOurs:
            return Seen(RUNNING, UNKNOWN)
        return Seen(RUNNING, OURS, f"{ours.stock >> 8:x}.{ours.stock & 0xFF:02x}", str(ours))

    def enter(self) -> None:
        self.wheel.send(ENTER_BOOT_PACKET)
        self.wheel.until(lambda: self.wheel.main.state == "loader", 2000)

    def send(self, packet: bytes) -> bool:
        w, loader = self.wheel, self.wheel.loader
        if not w.until(lambda: w.main.state == "loader" and loader.visible and not loader.busy, ANSWER):
            raise ConnectionError("the wheel is gone")
        answers = len(loader.answers)
        loader.offer(packet)
        self.sent += 1
        if self.sent - 1 == self.cut_at:
            w.run(0.5)
            w.power(False).run(50)
            raise ConnectionError("simulated power cut")
        if packet == FINISH_PACKET:
            w.until(lambda: w.main.state != "loader", ANSWER)
            return True
        return w.until(lambda: len(loader.answers) > answers, ANSWER)

    def settings(self) -> bytes | None:
        data = self._ask(SETTINGS, 1 + SETTINGS_SIZE)
        return data[1:] if data and len(data) == 1 + SETTINGS_SIZE else None

    def set_settings(self, data: bytes) -> bool:
        answer = self.wheel.computer.request(0x21, 9, 0x0300 | SETTINGS, bytes([SETTINGS]) + data)
        return self.wheel.until(lambda: answer, 2000) and answer[0] is not None


def with_sum(program: bytes) -> bytes:
    """Our program with its last word made right again after a change."""
    total = 0x811C9DC5
    for i in range(0, len(program) - 4, 4):
        total = (total ^ int.from_bytes(program[i:i + 4], "little")) * 0x01000193 & 0xFFFFFFFF
    return program[:-4] + total.to_bytes(4, "little")


def pretend_stock(lab: Lab) -> StockPackage:
    """Our program behind stock's USB number, in place of the private file."""
    ours, theirs = bytes.fromhex("0912 0100"), STOCK_VENDOR.to_bytes(2, "little") + bytes.fromhex("7770")
    at = lab.main.find(b"\x12\x01")
    while at >= 0 and lab.main[at + 8:at + 12] != ours:
        at = lab.main.find(b"\x12\x01", at + 1)
    if at < 0:
        raise ValueError("no USB device descriptor in the main program")
    return package(lab.panel, with_sum(lab.main[:at + 8] + theirs + lab.main[at + 12:]))


def switch_on(w: Wheel) -> str:
    """What the owner does after a power cut: off, on, and with Menu and View held if nothing comes."""
    for held in ((), ("MENU", "VIEW")):
        w.power(False).run(50)
        w.held |= set(held)
        end = starts(w)
        w.held -= {"MENU", "VIEW"}
        if end != "dead":
            break
    return end


def play(lab: Lab, folder: Path, cut: bool = False, say=print) -> tuple[Wheel, VirtualLink, Installer]:
    """From stock to ours and back, picking up after whatever goes wrong."""
    stock = StockPackage(lab.stock) if lab.stock else pretend_stock(lab)
    w = Lab(lab.panel, stock.part(MAIN), lab.seed, lab.quantum, lab.options).wheel()
    w.ready()
    link = VirtualLink(w)
    tool = None
    for goal in (OURS, STOCK):
        say(f"\n{'Install OpenVelocity' if goal == OURS else 'Put stock back'}")
        tool = Installer(link, stock, lab.main, folder / "update.json", lambda text: say(f"  {text}"))
        link.cut_at = link.sent + len(tool.plans[goal]) // 2 if cut else None
        for _ in range(3):
            try:
                tool.install() if goal == OURS else tool.restore()
                break
            except InstallError as exc:
                tool.say(f"STOPPED: {exc}")
                say(f"  (switching the wheel off and on: {switch_on(w)})")
    assert tool is not None
    return w, link, tool


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--stock", type=Path, help="the owner's private stock base file")
    parser.add_argument("--cut", action="store_true", help="cut the power halfway through each update")
    parser.add_argument("--report", type=Path, help="write the report someone would send when asking for help")
    args = parser.parse_args(argv)
    lab = Lab((args.folder / "panel.bin").read_bytes(), (args.folder / "main.bin").read_bytes(),
              stock=args.stock.read_bytes() if args.stock else None)
    print("SIMULATION. No real wheel is involved.")
    if not args.stock:
        print("No stock file given: our own program plays the part of stock.")
    with tempfile.TemporaryDirectory() as folder:
        _, link, tool = play(lab, Path(folder), args.cut)
        back = link.look() == Seen(RUNNING, STOCK, STOCK_VERSION) and not tool.path.exists()
        print(json.dumps(tool.inspect(), indent=1))
        if args.report:
            tool.report(args.report)
    print("Stock is back." if back else "STOCK IS NOT BACK.")
    return 0 if back else 1


if __name__ == "__main__":
    raise SystemExit(main())
