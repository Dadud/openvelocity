"""Our own pedals program on the simulated pedals chip, and side by side with stock's. Simulation only.

    python -m openvelocity.vwheel generated/openfw own-pedals
    python -m openvelocity.vwheel generated/openfw own-pedals-compare own-pedals-install own-pedals-back --pedals PEDALSFILE

The last three need the owner's private pedals file. The install runs use the loader in that file, not a stand-in.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from ..updater_sim import ANSWER, BLOCK_DATA, FINISH_PACKET, MAIN, StockPackage, boot_packet_block, boot_packet_erase
from .parts import Port, add_sum
from .pedals import APP, MARK, SAVED, PedalsChip, loader_in
from .usb import Computer
from .verdict import BLOCKED, Result, judge
from .world import MS, US, World

if TYPE_CHECKING:
    from .scenarios import Lab

ASK = bytes((0x64, 0xFE, 1)).ljust(63, b"\0")
REST = (300, 500, 700)
# Stock runs the converter at 27 MHz instead of at most 14, looks at the USB part before its clock is on, and opens the flash twice.
STOCK_SLIPS = ("converter clocked at 27000000 Hz", "0x40005c40 with its clock off", "flash keys given while it was open")


def report(*head: int) -> bytes:
    """One command of stock's, from a computer."""
    return bytes((0x64, *head)).ljust(63, b"\0")


class Bench:
    """One pedals program alone, with a base and a computer that hear everything."""

    def __init__(self, program: bytes, stock: bool = False, *, loader: bytes | None = None, rest: tuple[int, int, int] = REST,
                 start: bool = True):
        self.world = World(0, 20 * US)
        self.chip = PedalsChip(self.world, program, stock_loader=loader, clone=26 if stock or loader else None)
        self.computer = Computer(self.chip)
        self.heard: list[tuple[int, bytes]] = []
        self.base = Port(self.world, 921_600, lambda m: self.heard.append((self.world.now, m)))
        usart = self.chip.usarts[0x40013800]
        usart.sinks.append(self.base.receive)
        self.base.sink = usart.receive
        self.chip.press(*rest)
        if start:
            self.chip.power()
            self.until(lambda: self.heard and self.computer.ready_at is not None, 4000)
            self.run(150)

    def run(self, ms: float) -> None:
        self.world.run(round(ms * MS))

    def until(self, done, ms: int) -> bool:
        end = self.world.now + ms * MS
        while not done() and self.world.now < end:
            self.run(0.5)
        return bool(done())

    def says(self, *levels: int, ms: float = 70) -> tuple[int, int, int]:
        """Throttle, brake and clutch as the base hears them, once the readings have settled."""
        if levels:
            self.chip.press(*levels)
        self.run(ms)
        m = self.heard[-1][1]
        assert len(m) == 12 and m == add_sum(b"\x23\x01\x04\x01" + m[4:10]), m.hex()
        return tuple(int.from_bytes(m[i:i + 2], "little") for i in (4, 6, 8))   # type: ignore[return-value]

    def shows(self) -> tuple[int, int, int]:
        """The same, as the computer sees them."""
        last = [r for _, r in self.computer.reports if r[0] == 1][-1]
        return tuple(int.from_bytes(last[i:i + 2], "little") for i in (2, 4, 6))   # type: ignore[return-value]

    def tell(self, dead: tuple[int, int, int], shape: tuple[int, int, int], usb: bool) -> None:
        """New settings, given as throttle, brake, clutch."""
        values = (*dead[::-1], *shape[::-1])
        if usb:
            self.computer.outgoing.append(report(0x41, 0xE0, *values))
        else:
            self.base.send(add_sum(bytes((0x23, 1, 2, 2, *values))))
        self.run(750)                                            # saved after half a second

    def asks(self, *head: int) -> bytes:
        before = len(self.computer.reports)
        self.computer.outgoing.append(report(*head))
        self.until(lambda: any(r[0] == 0x64 for _, r in self.computer.reports[before:]), 100)
        return next((r for _, r in self.computer.reports[before:] if r[0] == 0x64), b"")

    @property
    def clean(self) -> bool:
        """Nothing unexpected. What stock's program and loader are known to do wrong is taken off the list first."""
        if self.chip.cpu.unaligned:
            for what in [m for m in self.world.misuse if any(known in m for known in STOCK_SLIPS)]:
                del self.world.misuse[what]
        return not self.world.missing and not self.world.misuse and not self.computer.errors


def asks_for_loader(bench: Bench, usb: bool) -> tuple[bytes, int]:
    """The page with the mark, and how often the chip restarted on the way."""
    before = len(bench.chip.resets)
    if usb:
        bench.computer.outgoing.append(ASK)
    else:
        bench.base.send(bytes((0x23, 1, 0x0F, 0x0F)).ljust(12, b"\0"))
    bench.run(400)
    at = MARK - 0x08000000
    return bytes(bench.chip.flash[at:at + 0x800]), len(bench.chip.resets) - before


def whole(lab: Lab) -> Result:
    """Our pedals, radio, panel and main programs and the computer."""
    from .stock_runs import controls_seen
    if not lab.own_pedals or not lab.radio:
        return Result("our pedals program", "logic", BLOCKED, "Needs our radio program, which needs a RISC-V compiler.")
    w = lab.wheel(radio_program=lab.radio, own_radio=True, pedals_program=lab.own_pedals)
    w.pedals.press(*REST)
    ready = w.ready()
    w.run(400)
    seen = []
    # how far each one is pressed: not at all, each alone, all
    for levels in (REST, (3900, 500, 700), (300, 3900, 700), (300, 500, 3900), (3900, 3900, 3900), REST):
        w.pedals.press(*levels)
        w.run(120)
        seen.append(controls_seen(w))
    apart = [tuple(i for i in range(len(seen[0])) if s[i] != seen[0][i]) for s in seen]
    alone = apart[1:4]
    held = (ready and all(alone) and sum(map(len, alone)) == len(set().union(*alone)) == len(apart[4]) and not apart[5]
            and not w.world.missing and not w.world.misuse and len(w.pedals.resets) == 1)
    return judge("our pedals program", "logic", held,
                 "With our own programs in the pedals, the radio, the panel and the main chip, each pedal reaches the computer by itself.",
                 w.world, measured={"bytes each pedal moves": str(alone), "released again": not apart[5]}, assumes=("A-54",))


def compare(lab: Lab) -> Result:
    from random import Random
    if not lab.pedals or not lab.own_pedals:
        return Result("our pedals program beside stock's", "logic", BLOCKED, "Needs the owner's pedals file: --pedals FILE.")
    dice, unlike, count = Random(1), [], 0

    def same(what: str, *values: object) -> None:
        nonlocal count
        count += 1
        if values[0] != values[1]:
            unlike.append(f"{what}: {values[0]!r} and {values[1]!r}")

    def positions(number: int, what: str) -> None:
        for _ in range(number):
            levels = tuple(dice.choice((dice.randrange(40, 4096), dice.randrange(200, 1500))) for _ in range(3))
            same(f"{what} {levels}", *(b.says(*levels) for b in benches))
            same(f"{what} {levels} on USB", *(b.shows() for b in benches))
    stock, ours = benches = [Bench(lab.pedals, True), Bench(lab.own_pedals)]
    positions(14, "at")
    for b in benches:
        b.run(500)                                               # both now ignore small changes
    settled = [b.says() for b in benches]
    at = ours.chip.levels
    small = tuple(min(4095, v + 15) for v in at.values())
    same("a small change at rest", *(b.says(*small) == s for b, s in zip(benches, settled)))
    same("version", *(b.asks(0x81, 1)[:5] for b in benches))
    for usb, dead, shape in ((True, (10, 20, 30), (0, 0, 0)), (False, (5, 0, 50), (2, 2, 2)), (True, (0, 90, 1), (1, 0, 2))):
        for b in benches:
            b.tell(dead, shape, usb)
        positions(4, f"dead zone {dead}, curve {shape}")
        same("what is saved", *(bytes(b.chip.flash[SAVED - 0x08000000:][:16]) for b in benches))
    for b in benches:                                            # a damaged message
        b.base.send(add_sum(bytes((0x23, 1, 2, 2, 1, 1, 1, 1, 1, 1)))[:-2] + b"\x01\x00")
        b.run(650)
    same("after a damaged message", *(bytes(b.chip.flash[SAVED - 0x08000000:][:16]) for b in benches))
    same("the mark, asked over USB", *(asks_for_loader(b, True) for b in benches))
    return judge("our pedals program beside stock's", "logic", not unlike and all(b.clean for b in benches),
                 "Given the same pedals, settings and commands, our program tells the base and the computer what stock's does.", ours.world,
                 measured={"cases": count, "different": len(unlike), "first": unlike[:3]})


# -- the real loader -------------------------------------------------------------------------------------------
def through_loader(before: bytes, after: bytes, loader: bytes, stock_first: bool, cut_at: int | None = None) -> tuple[Bench, dict[str, object]]:
    """Replace one program with another as the Tuner does, with stock's own loader doing the work."""
    b = Bench(before, loader=loader, start=False)
    b.chip.whole_start = True
    b.chip.pins = lambda port, pin: int(not b.chip.forced) if (port, pin) == ("B", 12) else None
    what: dict[str, object] = {}
    if stock_first:                                              # its start takes 2.3 s. `compare` shows that it leaves this mark
        b.chip.flash[MARK - 0x08000000:MARK - 0x08000000 + 4] = b"\1\0\0\0"
        b.chip.power()
    else:
        b.chip.power()
        b.until(lambda: b.computer.ready_at is not None, 3000)
        what["it started"] = b.computer.ready_at is not None
        b.computer.outgoing.append(ASK)
        b.run(200)
    count = StockPackage.block_count(len(after))
    plan = [boot_packet_erase(MAIN), *(boot_packet_block(MAIN, i, after[BLOCK_DATA * i:BLOCK_DATA * (i + 1)]) for i in range(count))]

    def in_loader() -> bool:
        return b.computer.ready_at is not None and b.computer.descriptors["device"][8:12] == bytes.fromhex("f5108070")

    def send(packets: list[bytes]) -> int:
        taken = 0
        for packet in packets:
            n = len(b.computer.reports)
            b.computer.outgoing.append(packet.ljust(64, b"\0"))
            taken += b.until(lambda: len(b.computer.reports) > n, 6000) and b.computer.reports[-1][1] == ANSWER
        return taken
    what["in the loader"] = b.until(in_loader, 3000)
    if cut_at is not None:
        send(plan[:cut_at])
        b.chip.power(False)
        b.run(100)
        b.chip.power()
        b.run(50)
        what["in the loader after a power cut"] = b.until(in_loader, 3000)
    what["messages taken"] = f"{send(plan)} of {len(plan)}"
    start = APP - 0x08000000
    what["whole"] = bytes(b.chip.flash[start:start + len(after)]) == after
    restarts = len(b.chip.resets)
    b.computer.outgoing.append(FINISH_PACKET.ljust(64, b"\0"))
    b.until(lambda: len(b.chip.resets) > restarts, 1000)
    what["new program"] = b.until(lambda: b.computer.ready_at is not None and not in_loader(), 4500)
    b.run(150)
    what["says"] = str(b.says(1500, 1000, 1900)) if b.heard else "nothing"
    what["loader untouched"] = bytes(b.chip.flash[:len(loader)]) == loader
    return b, what


def _exchange(lab: Lab, ours: bool) -> Result:
    name = "our pedals program installed" if ours else "stock's pedals program put back"
    if not lab.pedals or not lab.own_pedals:
        return Result(name, "logic", BLOCKED, "Needs the owner's pedals file: --pedals FILE.")
    programs = (lab.pedals, lab.own_pedals) if ours else (lab.own_pedals, lab.pedals)
    b, what = through_loader(*programs, loader_in(lab.pedals), ours, 5 if ours else None)
    held = (all(v is not False for v in what.values()) and len(set(str(what["messages taken"]).split(" of "))) == 1
            and b.clean and what["says"] == "(14464, 9984, 14464)")
    text = ("Stock's own pedals loader takes our program, also after a power cut during the update, and starts it." if ours else
            "Asked over USB, our program hands over to stock's own loader, which puts stock's program back and starts it.")
    return judge(name, "logic", held, text, b.world, measured=what)


def install(lab: Lab) -> Result:
    return _exchange(lab, True)


def back(lab: Lab) -> Result:
    return _exchange(lab, False)


RUNS = {"own-pedals": whole, "own-pedals-compare": compare, "own-pedals-install": install, "own-pedals-back": back}
