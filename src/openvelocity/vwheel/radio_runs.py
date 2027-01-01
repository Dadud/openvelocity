"""Our own radio program on the virtual wheel, and side by side with stock's. Simulation only.

    python -m openvelocity.vwheel generated/openfw own-radio own-radio-rim own-radio-compare --stock FILE --rim RIMFILE

`own-radio` needs nothing private. The radio's registers are a model (`air`), so nothing here shows that the driver
works on a real chip.
"""
from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING

from .ch58 import RadioChip, StockRadio
from .parts import Port, add_sum
from .verdict import BLOCKED, Result, judge
from .world import MS, US, World

if TYPE_CHECKING:
    from .scenarios import Lab

ASSUMES = ("A-06", "A-54", "A-55")


def needs(name: str, play: Callable[[Lab], Result], *files: str) -> Callable[[Lab], Result]:
    def run(lab: Lab) -> Result:
        missing = [f for f in ("radio", *files) if getattr(lab, f) is None]
        if missing:
            wanted = {"radio": "our radio program (build.py with a RISC-V compiler)", "stock": "the owner's stock base file",
                      "rim": "the owner's stock rim file", "own_rim": "our rim program (the same compiler)"}
            result = judge(name, "logic", None, f"Needs {' and '.join(wanted[f] for f in missing)}.")
            result.status = BLOCKED
            return result
        return play(lab)
    return run


def whole(lab: Lab) -> Result:
    """Our radio program between a stand-in rim and our main program, against the stand-in radio."""
    from .stock_runs import moved
    w, other = lab.wheel(radio_program=lab.radio, own_radio=True), lab.wheel()
    ready = w.ready() and other.ready()
    real, same = moved(w), moved(other)
    w.radio.rim = False
    w.run(1600)
    gone = w.radio.sent[-1][1][:21] == bytes(21)
    held = (ready and real == same and len(set(real)) == 5 and gone and all(len(m) == 55 for _, m in w.radio.sent)
            and not w.main.lost_ticks and not w.world.missing and not w.world.misuse and not w.radio.chip.restarts)
    return judge("our radio program", "logic", held,
                 "Our own radio program sends our main program the rim and pedals, and the computer sees what it sees with the stand-in.",
                 w.world, measured={"a silent rim becomes zeros": gone, "restarts": len(w.radio.chip.restarts)}, assumes=ASSUMES)


def with_rim(lab: Lab) -> Result:
    """The rim's own program on the other end."""
    from .ch32 import PINS
    from .stock_runs import KEYS, controls_seen
    w = lab.wheel(radio_program=lab.radio, own_radio=True, rim_program=lab.rim)
    ready = w.ready()
    idle, seen = controls_seen(w), {}
    for name in PINS:
        w.rim.press(name)
        w.run(40)
        now = controls_seen(w)
        seen[name] = tuple((i, idle[i] ^ now[i]) for i in KEYS if idle[i] != now[i])
        w.rim.press()
        w.run(40)
    own = [v for name, v in seen.items() if name != "4.7"]         # SELECT opens the screen's mode, not a game button
    lost = w.rim.chip.library.failed
    held = ready and all(own) and len(set(own)) == len(own) and lost <= 2 and not w.world.missing
    return judge("our radio with stock's rim program", "logic", held,
                 "Every button of the rim's own program reaches the computer through our radio program.", w.world,
                 measured={"controls seen": f"{len(set(own))} of {len(own)}", "packets without an answer": lost}, assumes=ASSUMES)


# -- side by side with stock ----------------------------------------------------------------------------------
class Bench:
    """One radio program alone. Everything that leaves its four ports and the air is kept."""

    def __init__(self, program: bytes, own: bool):
        self.world = World(0, 20 * US)
        self.radio = StockRadio(self.world, program, own)
        self.chip: RadioChip = self.radio.chip
        self.radio._pedals.sink = lambda byte, baud, when: None    # no pedals but those the test sends
        self.radio.rim, self.rim = False, True
        self.out: list[tuple[int, int, bytes]] = []
        self.answer = b""
        self.ports = [self._port(i) for i in range(4)]
        self.packet = add_sum(bytes((0x24, 1, 0, 0, 1, 2, 0x30, 8, 100, 0, 200, 0, 3, 4)), 1) + b"\0"
        self.world.every(5 * MS, self._rim, first=1 * MS)
        self.chip.power()
        self.run(40)

    def _port(self, number: int) -> Port:
        port = Port(self.world, 921_600, lambda m: self.out.append((self.world.now, number, m)))
        self.chip.uarts[number].sinks.append(port.receive)
        port.sink = self.chip.uarts[number].receive
        return port

    def _rim(self) -> None:
        if self.rim:
            self.answer = self.chip.library.packet(self.packet) or self.answer

    def run(self, ms: int) -> None:
        self.world.run(ms * MS)

    def tell(self, number: int, data: bytes, ms: int = 15) -> tuple[dict[int, list[bytes]], bytes]:
        """What each port says in answer, each thing once, and what the rim gets. Always 1 ms before a rim packet: were the
        two to cross, which one counts first would be luck."""
        before, seen = len(self.out), {}
        self.ports[number].send(data)
        self.run(ms)
        for _, port, m in self.out[before:]:
            if port == 1 and len(m) == 55:
                m = m[:16] + bytes(5) + m[21:]                     # past the rim's 16 bytes stock sends what lay in the buffer
            if m not in seen.setdefault(port, []):
                seen[port].append(m)
        return seen, self.answer


def words(*values: int) -> bytes:
    return b"".join(v.to_bytes(2, "little") for v in values)


def messages() -> Iterator[tuple[str, int, bytes]]:
    """Every message the facts name, good and bad. Port 3 comes once: stock loses what follows there (EV-361)."""
    def color(*rgb: int) -> bytes:
        return add_sum(bytes((0x24, 0x0F, 1, 2, *rgb)).ljust(19, b"\0"), 1)
    yield "color, nothing plugged in", 1, color(1, 2, 3)
    for port in (0, 2):
        yield "pedals", port, add_sum(b"\x23\x01\0\0" + words(port + 1, 500, 1000))
    yield "other pedals", 0, add_sum(b"\x23\x11\0\0" + words(7, 8, 9))
    yield "pedals, wrong sum", 0, add_sum(b"\x23\x01\0\0" + words(9, 9, 9))[:-1] + b"\x77"
    yield "panel", 3, add_sum(bytes((0x80, 0x36, 1, 2, 3, 4, 5, 6)))
    yield "color with a panel", 1, color(11, 21, 31)
    yield "panel", 0, add_sum(bytes((0x80, 0x36, 9, 2, 3, 4, 5, 6)))
    yield "panel, wrong sum", 0, add_sum(bytes((0x80, 0x36, 9, 2, 3, 4, 5, 7)))[:-1] + b"\x77"
    yield "color with two panels", 1, color(12, 22, 32)
    for port in (0, 2):
        for kind in (0, 4, 8, 12):
            yield "accessory", port, bytes((0x24, 0x20, 2, kind, 0x55, 0x66, 0x77, 0x88))
            yield "color with an accessory", 1, color(13, 23, 33)
        yield "long accessory message", port, bytes((0x24, 0x20, 2, 1, 0x55, 0x66)) + bytes(58)
    yield "rim off", 1, add_sum(bytes((0x24, 1, 1, 1, 0, 0))) + bytes(4)
    yield "rim off, wrong sum", 1, bytes((0x24, 1, 1, 1)).ljust(12, b"\0")
    yield "to the pedals", 1, bytes((0x23, 1, 2, 2)).ljust(12, b"\0")
    yield "to the panel", 1, bytes((3, 0x21, 1, 2, 3, 0x2A, 0))
    yield "nonsense", 1, bytes(range(40))


def compare(lab: Lab) -> Result:
    from ..updater_sim import StockPackage
    from .stock_runs import RADIO
    assert lab.radio and lab.stock
    stock, ours = Bench(StockPackage(lab.stock).part(RADIO), False), Bench(lab.radio, True)
    same_air = (stock.chip.library.address, stock.chip.library.channel) == (ours.chip.library.address, ours.chip.library.channel)
    told = list(messages())
    for bench in (stock, ours):                                    # both start out answering the rim with their own filling
        bench.tell(1, told[0][2])
    unlike = [f"{name} on port {port}" for name, port, data in told if stock.tell(port, data) != ours.tell(port, data)]
    quiet = []
    for bench in (stock, ours):                                    # everything falls silent
        bench.rim, before = False, len(bench.out)
        bench.run(1500)
        sent = [m for _, port, m in bench.out[before:] if port == 1]
        quiet.append(([i for i, (a, b) in enumerate(zip(sent, sent[1:])) if a[21:] != b[21:] or a[:16] != b[:16]], sent[-1]))
    held = same_air and not unlike and quiet[0] == quiet[1] and len(quiet[0][0]) > 1 and not ours.world.missing and not ours.world.misuse
    return judge("our radio against stock's", "logic", held,
                 "Given the same messages, our radio program and stock's say the same on every port and to the rim, "
                 "and forget silent parts at the same message.", ours.world,
                 measured={"messages tried": len(told), "answered differently": "; ".join(unlike) or "none", "same address and channel": same_air,
                           "messages until each part is forgotten": f"{quiet[0][0]} and {quiet[1][0]}"}, assumes=ASSUMES)


RUNS = {"own-radio": needs("our radio program", whole),
        "own-radio-rim": needs("our radio with stock's rim program", with_rim, "rim"),
        "own-radio-compare": needs("our radio against stock's", compare, "stock")}
