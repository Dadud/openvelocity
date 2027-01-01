"""The owner's stock firmware on the virtual wheel, next to ours. Simulated only: nothing here reaches a wheel.

    python -m openvelocity.vwheel generated/openfw stock-start stock-controls stock-panel stock-force stock-install --stock FILE

The two stock programs run unchanged, from the private base file. The motor chip, radio and display stay the
stand-ins they are for our programs. Stock needs a chip like the one it was made for (`clone.py`) and
the "I'm here" of the console chip (`i2c.ConsoleChip`). Every kind of chip its start-up knows is tried where it matters.
A few minutes each; PyPy is about three times as fast.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING

from ..updater_sim import MAIN, MOTOR, PANEL, RADIO, StockPackage, stock_plan
from .clone import KINDS
from .loader import Updater
from .verdict import BLOCKED, Result, judge
from .wheel import MAIN_BUTTONS, MS, PANEL_BUTTONS, Wheel

if TYPE_CHECKING:
    from .scenarios import Lab

BUTTONS = [b for b in (*PANEL_BUTTONS, *MAIN_BUTTONS) if b not in ("POWER", "SPARE")]
KEYS = range(5, 57)   # everything in control report 1 after its number and the steering


def on_stocks_chip(lab: Lab, kind: int = KINDS[-1], **more) -> Lab:
    return replace(lab, options={**lab.options, "clone": kind, "console_chip": True, **more})


def with_stock(lab: Lab, kind: int = KINDS[-1]) -> Lab:
    """The same lab with stock's two programs instead of ours."""
    assert lab.stock
    package = StockPackage(lab.stock)
    return replace(on_stocks_chip(lab, kind), panel=package.part(PANEL), main=package.part(MAIN))


def needs_file(name: str, play: Callable[[Lab], Result]) -> Callable[[Lab], Result]:
    def run(lab: Lab) -> Result:
        if lab.stock is None:
            result = judge(name, "logic", None, "Needs the owner's stock base file.")
            result.status = BLOCKED
            return result
        return play(lab)
    return run


def identity(w: Wheel) -> str:
    d = w.computer.descriptors.get("device", bytes(18))
    return f"{int.from_bytes(d[8:10], 'little'):04x}:{int.from_bytes(d[10:12], 'little'):04x} version {d[13]:x}.{d[12]:02x}"


def odd(w: Wheel) -> str:
    """What stock does that ST's chip would ignore or forbid. It works on the wheel, so it's an observation, not a fault."""
    seen = "; ".join(w.world.misuse) or "nothing"
    w.world.misuse.clear()
    return seen


def controls_seen(w: Wheel) -> bytes:
    return next((r for _, r in reversed(w.computer.reports) if r[0] == 1), bytes(57))


def start(lab: Lab) -> Result:
    """Does stock start, for each kind of chip it knows?"""
    ready, w = {}, None
    for kind in KINDS:
        w = with_stock(lab, kind).wheel()
        ready[kind] = w.ready() and w.motor.aligned and not w.computer.errors and len(w.main.resets) == len(w.panel.resets) == 1
    assert w
    w.until(lambda: len(w.screen.values) > 100, 300)
    seen = w.computer.descriptors
    inside = all(seen[name] in (lab.stock or b"") for name in ("device", "report"))   # read over USB, found in the file
    return judge("stock starts", "logic", all(ready.values()) and inside and len(w.screen.values) > 100,
                 "Stock's own programs start, find the center, fill the display and are accepted by a computer.", w.world,
                 measured={"USB identity": identity(w), "description bytes": len(seen["report"]),
                           "chip kinds that start": sum(ready.values()), "display values": len(w.screen.values),
                           "ready after ms": (w.computer.ready_at or 0) // MS, "unlike ST's chip": odd(w)})


def pressed(lab: Lab) -> dict[str, tuple]:
    """For each button: what changes in the control report."""
    w = lab.wheel()
    w.ready()
    w.run(150)
    found = {}
    for button in BUTTONS:
        before = controls_seen(w)
        w.held.add(button)
        w.run(45)
        after = controls_seen(w)
        w.held.discard(button)
        w.run(45)
        found[button] = tuple((i, before[i] ^ after[i]) for i in KEYS if before[i] != after[i])
    return found


def controls(lab: Lab) -> Result:
    """Every button on stock and on ours."""
    stock, ours = pressed(with_stock(lab)), pressed(on_stocks_chip(lab))
    same = [b for b in BUTTONS if stock[b] == ours[b] and stock[b]]
    other = {b: (stock[b], ours[b]) for b in BUTTONS if stock[b] != ours[b]}
    quiet = [b for b in BUTTONS if not stock[b] and not ours[b]]
    return judge("buttons, stock against ours", "logic", len(same) >= 8 and not any(s for s, _ in other.values()),
                 "Every button stock reports to the computer, ours reports in the same place.",
                 measured={"the same": " ".join(same), "neither reports": " ".join(quiet),
                           "only ours reports": " ".join(other)})


def mixed(lab: Lab) -> Result:
    """Our main program with stock's panel program left alone, as after a first install (v1)."""
    ours = on_stocks_chip(lab)
    mix = replace(ours, panel=StockPackage(lab.stock or b"").part(PANEL))
    want, got = pressed(ours), pressed(mix)
    wrong = [b for b in BUTTONS if want[b] != got[b]]
    forces = felt(mix)
    return judge("our main program with stock's panel", "logic",
                 not wrong and all(got[b] for b in MAIN_BUTTONS if b in BUTTONS) and sum(map(bool, got.values())) >= 8
                 and all(abs(a - b) < 0.02 for a, b in zip(forces, (0.8, -0.8, 0.3, -0.05, 1.0))),
                 "The panel's buttons arrive as with our own panel program, and so does a game's force.",
                 measured={"work": " ".join(b for b in BUTTONS if got[b]), "different": " ".join(wrong) or "none",
                           "force": str(forces)}, assumes=("A-35",))


def felt(lab: Lab) -> list[float]:
    """Share of full force the motor chip asks for, for a few forces from a game."""
    w = lab.wheel()
    w.ready()
    slot, found = w.start_constant(0), []
    w.run(60)
    for level in (8000, -8000, 3000, -500, 10000):
        w.send(w.constant(slot, level))
        w.run(30)
        found.append(round(w.motor.request / (w.motor.settings or bytes(18))[7] * 100, 3))
    return found


def force(lab: Lab) -> Result:
    """A game's force through stock's main program and through ours. The motor chip is the same stand-in."""
    stock, ours = felt(with_stock(lab)), felt(on_stocks_chip(lab))
    wanted = [0.8, -0.8, 0.3, -0.05, 1.0]
    held = all(abs(a - c) < 0.02 for a, c in zip(stock, wanted)) and all(abs(a - b) < 0.02 for a, b in zip(stock, ours))
    return judge("game force, stock against ours", "logic", held,
                 "Both main programs hand the same force to the motor chip.",
                 measured={"stock": str(stock), "ours": str(ours)}, assumes=("A-35",))


def install(lab: Lab) -> Result:
    """From our programs to stock in update mode, with the stock Tuner's own packets, then switch it on."""
    from .scenarios import starts
    stock = StockPackage(lab.stock or b"")
    ends = {}
    w = None
    for kind in KINDS:
        w = on_stocks_chip(lab, kind).wheel()
        w.ready()
        before = identity(w)
        for tag in (RADIO, MOTOR):
            w.loader.good[tag].add(stock.part(tag))
        update = Updater(w, stock_plan(stock))
        w.until(lambda: update.result, 60_000)
        w.power(False).run(50)
        arrived = all(chip.flash[0x10000:0x10000 + len(stock.part(tag))] == stock.part(tag)
                      for chip, tag in ((w.panel, PANEL), (w.main, MAIN)))
        ends[kind] = (update.result == "finished" and arrived and starts(w) == "runs" and w.until(lambda: w.motor.aligned, 1000)
                      and not w.loader.refused and identity(w) != before)
    assert w
    return judge("stock installed over ours", "recovery", all(ends.values()),
                 "Every byte of stock arrives and stock runs afterwards. The loader is a stand-in.", w.world,
                 measured={"chip kinds that end well": sum(ends.values()), "USB identity afterwards": identity(w),
                           "unlike ST's chip": odd(w)})


RUNS = {"stock-start": needs_file("stock starts", start),
        "stock-controls": needs_file("buttons, stock against ours", controls),
        "stock-panel": needs_file("our main program with stock's panel", mixed),
        "stock-force": needs_file("game force, stock against ours", force),
        "stock-install": needs_file("stock installed over ours", install)}
