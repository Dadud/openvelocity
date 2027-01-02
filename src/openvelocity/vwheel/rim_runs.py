"""Our own rim program on the virtual wheel, and side by side with stock's. Simulation only.

    python -m openvelocity.vwheel generated/openfw own-rim own-rim-plug own-rim-compare --rim RIMFILE

Only `own-rim-compare` needs a private file. The radio's registers are a model (`air`), so nothing here shows that the
driver works on a real chip.
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING

from .ch32 import MARK, PAD_LEFT, PAD_RIGHT, PINS, StockRim
from .parts import Port, add_sum
from .radio_runs import ASSUMES, needs
from .usb import Computer
from .verdict import Result, judge
from .world import MS, US, World

if TYPE_CHECKING:
    from .scenarios import Lab

UPDATE = bytes((0x64, 0xFE, 1)).ljust(64, b"\0")                   # asks the rim for its loader (EV-251)


def whole(lab: Lab) -> Result:
    """Our rim, our radio program, our main program and the computer: nobody else's code but the motor's stand-in."""
    from ..settings import REPORT_ID, Bind, Settings
    from dataclasses import replace
    from .stock_runs import KEYS, controls_seen
    w = lab.wheel(radio_program=lab.radio, own_radio=True, rim_program=lab.own_rim, own_rim=True)
    ready = w.ready()
    settings = replace(Settings(), binds=(Bind("e1_right", "volume_up"), Bind("e1_left", "volume_down")))
    w.computer.request(0x21, 9, 0x0300 | REPORT_ID, bytes([REPORT_ID]) + settings.encode())
    w.run(100)
    idle, seen = controls_seen(w), {}
    for name in PINS:
        w.rim.press(name)
        w.run(40)
        now = controls_seen(w)
        seen[name] = tuple((i, idle[i] ^ now[i]) for i in KEYS if idle[i] != now[i])
        w.rim.press()
        w.run(40)
    clicks = []
    for counts in (1, 4, -4):                                      # one movement has to be one key press
        since = w.world.now
        w.rim.turn(0, counts)
        w.run(200)
        clicks.append([r[1] for at, r in w.computer.reports if at > since and r[0] == 0x4E and r[1]])
    w.rim.chip.pads.update({PAD_LEFT: 3900, PAD_RIGHT: 3900})
    w.run(150)
    now = controls_seen(w)
    pulled = [int.from_bytes(now[i:i + 2], "little") - int.from_bytes(idle[i:i + 2], "little") for i in (21, 23)]
    own = [v for name, v in seen.items() if name != "4.7"]         # SELECT opens the screen's mode, not a game button
    lit = light(w.rim.chip.lights[-1])[3] == bytes((0xEA, 0xEA, 0))  # from our main program, by radio (EV-374)
    lost = w.rim.chip.library.failed
    w.held.add("POWER")
    w.run(3200)
    dark = max(map(max, light(w.rim.chip.lights[-1])[3:])) <= 2       # switched off, not blinking. Two never go out quite
    w.held.discard("POWER")
    held = (ready and all(own) and len(set(own)) == len(own) and clicks == [[1], [1], [2]] and min(pulled) > 60_000 and lit and dark
            and lost <= 2 and not w.world.missing and not w.world.misuse and not w.rim.chip.restarts and not w.radio.chip.restarts)
    return judge("our rim program", "logic", held,
                 "With our own programs in the rim, the radio, the panel and the main chip, every button, paddle and dial reaches the "
                 "computer, and the rim's lights take the color our main program sends and go dark when the wheel is switched off.", w.world,
                 measured={"controls seen": f"{len(set(own))} of {len(own)}", "key presses per dial movement": str([len(c) for c in clicks]),
                           "packets without an answer": lost, "paddles pulled": str(pulled), "a color reaches the lights": lit, "dark when off": dark}, assumes=ASSUMES)


# -- alone ----------------------------------------------------------------------------------------------------
def light(pulses: bytes) -> list[bytes]:
    """The twenty colors as red, green, blue, out of the widths sent to the lights."""
    bits = "".join("1" if width > 45 else "0" for width in pulses[:480])
    grb = [int(bits[i:i + 24], 2).to_bytes(3, "big") for i in range(0, 480, 24)]
    return [bytes((g[1], g[0], g[2])) for g in grb]


class Bench:
    """One rim program alone. The test is the base: it hears every packet and answers as it likes."""

    def __init__(self, program: bytes, own: bool, plug: bool = False):
        self.world = World(0, 20 * US)
        self.answer: bytes = bytes(20)
        number = int.from_bytes(StockRim.NUMBER[:4], "little")
        address = 0x71000000 | (number >> 16 & 255) << 15 | (number >> 8 & 255) << 7 | (number & 255) + (number >> 24) >> 1
        self.base = SimpleNamespace(rim=True, own_rim=None, chip=SimpleNamespace(
            running=True, data_flash=bytearray(8),
            library=SimpleNamespace(address=address, channel=address % 24, packet=lambda data: self.answer)))
        self.rim = StockRim(self.world, program, self.base, own)   # type: ignore[arg-type]
        self.chip = self.rim.chip
        self.computer = Computer(self.chip) if plug else None      # type: ignore[arg-type]
        self.chip.power()
        self.run(700)

    def run(self, ms: int) -> None:
        self.world.run(ms * MS)

    def says(self, ms: int = 30) -> bytes:
        before = len(self.rim.sent)
        self.run(ms)
        assert len(self.rim.sent) > before, "the rim went silent"
        return self.rim.sent[-1][1]

    def shows(self, ms: int = 30) -> list[bytes]:
        self.run(ms)
        return light(self.chip.lights[-1]) if self.chip.lights else []

    def moved(self, dial: int, counts: int) -> bytes:
        """What the message says of both dials after a movement."""
        before = len(self.rim.sent)
        self.rim.turn(dial, counts)
        self.run(110)
        told = {m[12:14] for _, m in self.rim.sent[before:]} - {bytes(2)}
        return told.pop() if len(told) == 1 else bytes(len(told))


def color(*rgb: int) -> bytes:
    return add_sum(bytes((0x24, 0x0F, 2, 1, *rgb)).ljust(19, b"\0"), 1)


OFF = add_sum(bytes((0x24, 1, 1, 1, 0, 0))).ljust(20, b"\0")


def blinks(bench: Bench) -> list[tuple[float, bytes]]:
    """The base falls silent: when the lights change, in tenths of a second from then, and to what."""
    since, before = bench.world.now, len(bench.chip.lights)
    bench.base.rim = False
    seen: list[tuple[float, bytes]] = []
    for _ in range(280):
        bench.run(20)
        now = light(bench.chip.lights[-1])[3]
        if len(bench.chip.lights) > before and (not seen or seen[-1][1] != now):
            seen.append(((bench.world.now - since) / MS, now))
    return seen


def compare(lab: Lab) -> Result:
    from random import Random
    assert lab.own_rim and lab.rim
    stock, ours = benches = Bench(lab.rim, False), Bench(lab.own_rim, True)
    dice, unlike = Random(1), []

    def same(what: str, *values: object) -> None:
        if values[0] != values[1]:
            unlike.append(f"{what}: {values[0]!r} and {values[1]!r}")
    same("address", *((b.chip.library.address, b.chip.library.channel) for b in benches))
    names = list(PINS)
    tries = [(), *((n,) for n in names), *(tuple(dice.sample(names, dice.randrange(2, 8))) for _ in range(40))]
    for held in tries:
        for b in benches:
            b.rim.press(*held)
        same("+".join(held), *(b.says(25) for b in benches))
    for b in benches:
        b.rim.press()
    for left, right in ((0, 0), (4095, 0), (0, 4095), (2047, 1234), (4, 5)):
        for b in benches:
            b.chip.pads.update({PAD_LEFT: left, PAD_RIGHT: right})
        same(f"paddles {left} {right}", *(b.says() for b in benches))
    turns = [(0, 3), (1, 5), (0, 1), (0, -2), (1, -4), (1, 100), (0, 60)]     # never back across where it started: stock loses a count there
    for dial, counts in turns:
        same(f"dial {dial} by {counts}", *(b.moved(dial, counts) for b in benches))
    colors = [(0x11, 0x22, 0x33), (0, 4, 255), (5, 6, 9), (255, 255, 255), (0, 0, 0), *(tuple(dice.randbytes(3)) for _ in range(8))]
    for rgb in colors:
        for b in benches:
            b.answer = color(*rgb)
        same(f"color {rgb}", *(b.shows() for b in benches))
    for odd in (b"\x24\x0f\1\2\x55\x55\x55".ljust(20, b"\0"), b"\x23\x0f\2\1\x55\x55\x55".ljust(20, b"\0"), bytes(20)):
        for b in benches:
            b.answer = odd
        same(f"answer {odd[:4].hex()}", *(b.shows() for b in benches))
    lost = [blinks(b) for b in benches]
    early = [[(round(at / 100), rgb) for at, rgb in one] for one in lost]
    timing = max((abs(a[0] - b[0]) for a, b in zip(*lost)), default=999.0)
    same("blinking without a base", *([rgb for _, rgb in one] for one in early))
    for b in benches:
        b.base.rim, b.answer = True, color(1, 2, 200)
    same("the base is back", *(b.shows(60) for b in benches))
    for b in benches:
        b.answer = OFF
    same("switched off", *(b.shows(60) for b in benches))
    for b in benches:
        b.answer = color(9, 9, 99)
    same("a color after that", *(b.shows(60) for b in benches))
    held = not unlike and len(lost[0]) > 4 and timing <= 40 and not ours.world.missing and not ours.world.misuse and not ours.chip.restarts
    return judge("our rim against stock's", "logic", held,
                 "Given the same buttons, paddles, dials and answers from the base, our rim program and stock's send the same bytes and "
                 "show the same colors.", ours.world,
                 measured={"button combinations": len(tries), "paddle, dial and color cases": 5 + len(turns) + len(colors) + 3,
                           "different": "; ".join(unlike)[:600] or "none", "blinks apart by ms at most": round(timing)}, assumes=ASSUMES)


def asks_for_loader(program: bytes, own: bool) -> tuple[bytes | None, int, Bench]:
    """What is left in the mark's page after the computer's request, and how often the chip restarted."""
    b = Bench(program, own, plug=True)
    assert b.computer
    for _ in range(100):
        if b.computer.ready_at is not None:
            break
        b.run(20)
    b.computer.outgoing.append(UPDATE)
    b.run(200)
    return b.chip.mark_page, len(b.chip.restarts), b


def plug(lab: Lab) -> Result:
    """The rim on its own cable, off the wheel: a computer sees it, and can ask it for the loader."""
    assert lab.own_rim
    b = Bench(lab.own_rim, True, plug=True)
    b.base.rim = False
    assert b.computer
    b.run(300)
    ready, seen = b.computer.ready_at is not None, {}
    for name in PINS:
        b.rim.press(name)
        b.run(20)
        seen[name] = b.computer.reports[-1][1][1:5] if b.computer.reports else b""
    b.rim.press()
    b.run(20)
    rest = b.computer.reports[-1][1][1:5] if b.computer.reports else b""
    who = b.computer.request(0xA1, 1, 0x0350, length=33)
    b.run(20)
    named = bool(who and who[0] and who[0][1:13] == b"OpenVelocity" and who[0][14] == 2)
    page, restarts, asked = asks_for_loader(lab.own_rim, True)
    wanted = MARK.to_bytes(4, "little") + bytes(252)
    problems = b.computer.errors + asked.computer.errors if asked.computer else []
    held = (ready and named and len(set(seen.values()) | {rest}) == len(PINS) + 1 and page == wanted and restarts == 1 and not problems
            and not b.chip.restarts and not any(x.world.missing or x.world.misuse for x in (b, asked)))
    return judge("our rim on its own cable", "logic", held,
                 "A computer finds the rim, sees every button, and when it asks, the rim leaves the mark for stock's loader and restarts.",
                 b.world, measured={"buttons told apart": len(set(seen.values())), "says who it is": named, "restarts when asked": restarts,
                                    "USB errors": "; ".join(problems) or "none"}, assumes=("A-06",))


RUNS = {"own-rim": needs("our rim program", whole, "own_rim"),
        "own-rim-plug": needs("our rim on its own cable", plug, "own_rim"),
        "own-rim-compare": needs("our rim against stock's", compare, "own_rim", "rim")}
