"""The owner's stock firmware on the virtual wheel, next to ours. Simulated only: nothing here reaches a wheel.

    python -m openvelocity.vwheel generated/openfw stock-start stock-controls stock-panel stock-force stock-install stock-motor stock-radio stock-rim
        --stock FILE

The stock programs run unchanged, from the private base file: main and panel, and in `stock-motor` and
`stock-radio` the motor and radio programs. The display stays the stand-in it is for our programs, and so do the motor chip and
radio everywhere else. Stock needs a chip like the one it was made for (`clone.py`) and
the "I'm here" of the console chip (`i2c.ConsoleChip`). Every kind of chip its start-up knows is tried where it matters.
A few minutes each; PyPy is about three times as fast.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING

from ..updater_sim import MAIN, MOTOR, PANEL, RADIO, StockPackage, stock_plan
from .ch32 import PINS
from .clone import KINDS
from .loader import Updater
from .parts import GAME_FULL, eased
from .physics import Hands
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
                 and all(abs(a - b) < 0.02 for a, b in zip(forces, map(settled, FORCES))),
                 "The panel's buttons arrive as with our own panel program, and so does a game's force.",
                 measured={"work": " ".join(b for b in BUTTONS if got[b]), "different": " ".join(wrong) or "none",
                           "force": str(forces)}, assumes=("A-35",))


def panel_left(lab: Lab) -> Result:
    """Stock's main program with our panel program left on, as after putting only the main chip back."""
    want, got = pressed(with_stock(lab)), pressed(replace(with_stock(lab), panel=lab.panel))
    wrong = [b for b in BUTTONS if want[b] != got[b]]
    return judge("stock's main program with our panel", "logic", not wrong and sum(map(bool, got.values())) >= 8,
                 "Every button reports what it does with stock's own panel program.",
                 measured={"work": " ".join(b for b in BUTTONS if got[b]), "different": " ".join(wrong) or "none"}, assumes=("A-35",))


FORCES = (8000, -8000, 3000, -500, 10000)


def settled(level: int) -> float:
    """What stock's motor program makes of a constant force once it has settled (EV-241)."""
    return eased(level / 10000) * GAME_FULL


def felt(lab: Lab) -> list[float]:
    """Share of full force the motor chip asks for, for a few forces from a game."""
    w = lab.wheel(hands=Hands(400.0, 5.0))      # held fast: the wheel's own spring and drag stay out of it
    w.ready()
    slot, found = w.full_force().start_constant(0), []
    w.run(60)
    for level in FORCES:
        w.send(w.constant(slot, level))
        w.run(30)
        found.append(round(w.motor.request / (w.motor.settings or bytes(18))[7] * 100, 3))
    return found


def force(lab: Lab) -> Result:
    """A game's force through stock's main program and through ours. The motor chip is the same stand-in."""
    stock, ours = felt(with_stock(lab)), felt(on_stocks_chip(lab))
    wanted = [settled(f) for f in FORCES]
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


LEVELS = (1000, 2000, 4000, 7000, 10000, -10000)


def asked(w: Wheel, wait: int) -> tuple[list[float], dict[str, tuple], float]:
    """Share of full force for each level, what each panel button changes, and the force long after the link is cut."""
    from .scenarios import set_strength
    w.hands.stiffness, w.hands.damping, w.hands.aim = 80.0, 2.0, w.plant.angle
    set_strength(w, 50)          # at 100 the guessed supply gives up at the last step, which isn't the question here
    slot, found = w.start_constant(0), []
    w.run(wait)
    buttons = {}
    for button in PANEL_BUTTONS:
        before = controls_seen(w)
        w.held.add(button)
        w.run(45)
        after = controls_seen(w)
        w.held.discard(button)
        w.run(45)
        buttons[button] = tuple((i, before[i] ^ after[i]) for i in KEYS if before[i] != after[i])
    for level in LEVELS:
        w.send(w.constant(slot, level))
        w.run(80)
        found.append(round(w.motor.request, 3))
    for wire in w.motor_wires:
        wire.cut = True
    w.run(400)
    return found, buttons, w.motor.request


def motor(lab: Lab) -> Result:
    """Stock's motor program between our two programs and a simulated motor, and the stand-in in the same place."""
    w = lab.wheel(motor_program=StockPackage(lab.stock or b"").part(MOTOR), hands=Hands(0.0, 0.0))   # let go: it turns itself
    began, saved = w.plant.angle, bytes(w.motor.chip.flash)
    ready = w.ready(9000)
    aligned, turned = w.world.now // MS, w.plant.angle - began
    real, buttons, kept = asked(w, 60) if ready else ([], {}, 0.0)
    push = w.plant.torque
    other = lab.wheel()
    other.ready()
    stand_in, same, _ = asked(other, 60)
    held = (ready and real == sorted(real[:-1]) + real[-1:] and real[0] > 0 and abs(real[-1] + real[-2]) < 0.01
            and all(abs(a - b) < 0.01 for a, b in zip(real, stand_in)) and buttons == same and all(buttons.values()) and abs(kept - real[-1]) < 0.02 and push < 0
            and w.motor.chip.flash == saved and not w.world.missing)
    return judge("stock's motor program", "logic", held,
                 "Stock's own motor program finds the center, passes the panel's buttons on, and turns a game's force into current. "
                 "With the link to the main chip cut it keeps the force. Its saved angles stay as they were.", w.world,
                 measured={"ready after ms": aligned, "turns to find the center, rad": round(turned, 2),
                           "buttons": "as with the stand-in" if buttons == same else str(buttons), "game force at strength 50": str(LEVELS), "the program asks for": str(real), "the stand-in asks for": str(stand_in),
                           "400 ms after the link is cut": round(kept, 3), "torque then, Nm": round(push, 2), "unlike the documents": odd(w)},
                 assumes=("A-37", "A-52", "A-53"))


def moved(w: Wheel) -> list[bytes]:
    """The control report after each thing the rim and pedals do."""
    found = []
    for name, value in (("buttons", b"\x05\x80\x01"), ("paddles", (200, 1800)), ("pedals", (1000, 2000, 3000)), ("dials", (3, 2)),
                        ("buttons", bytes(3))):
        setattr(w.radio, name, value)
        w.run(60)
        found.append(controls_seen(w))
    return found


def radio(lab: Lab) -> Result:
    """Stock's radio program between a stand-in rim and our main program, and our stand-in in its place."""
    w, other = lab.wheel(radio_program=StockPackage(lab.stock or b"").part(RADIO)), lab.wheel()
    ready = w.ready() and other.ready()
    real, same = moved(w), moved(other)
    before = len(w.radio.sent)
    w.run(200)
    gaps = [(b[0] - a[0]) / MS for a, b in zip(w.radio.sent[before:], w.radio.sent[before + 1:])]
    w.radio.rim = False
    w.run(50)
    before = len(w.radio.sent)
    w.run(200)
    alone = [(b[0] - a[0]) / MS for a, b in zip(w.radio.sent[before:], w.radio.sent[before + 1:])]
    w.run(1200)
    gone = w.radio.sent[-1][1][:21] == bytes(21)
    held = (ready and real == same and len(set(real)) == 5 and not w.main.lost_ticks and gone and all(len(m) == 55 for _, m in w.radio.sent[2:])
            and not w.world.missing)
    return judge("stock's radio program", "logic", held,
                 "Stock's own radio program sends our main program the rim and pedals, and the computer sees what it sees with the stand-in. "
                 "The rim, the pedals and the maker's radio library are stand-ins.", w.world,
                 measured={"ms between messages": round(sum(gaps) / len(gaps), 2) if gaps else 0,
                           "without a rim": round(sum(alone) / len(alone), 2) if alone else 0, "a silent rim becomes zeros": gone,
                           "unlike the documents": odd(w)}, assumes=("A-06", "A-54"))


def rim(lab: Lab) -> Result:
    """Stock's rim program, through stock's radio program, to our main program and the computer."""
    from ..settings import REPORT_ID, Bind, Settings
    if not lab.rim:
        missing = judge("stock's rim program", "logic", None, "Needs the owner's stock rim file (--rim FILE).")
        missing.status = BLOCKED
        return missing
    w = lab.wheel(radio_program=StockPackage(lab.stock or b"").part(RADIO), rim_program=lab.rim)
    settings = replace(Settings(), binds=(Bind("e1_right", "volume_up"), Bind("e1_left", "volume_down")))
    ready = w.ready()
    w.computer.request(0x21, 9, 0x0300 | REPORT_ID, bytes([REPORT_ID]) + settings.encode())
    w.run(100)
    assert w.rim
    seen = {}
    idle = controls_seen(w)
    for name in PINS:
        w.rim.press(name)
        w.run(60)
        now = controls_seen(w)
        seen[name] = tuple((i, idle[i] ^ now[i]) for i in KEYS if idle[i] != now[i])
        w.rim.press()
        w.run(60)
    clicks = []
    for counts in (1, 2, 4, 4, -4):        # a click may be 1, 2 or 4 counts: each time it has to be one key press
        since = w.world.now
        w.rim.turn(0, counts)
        w.run(250)
        clicks.append([r[1] for at, r in w.computer.reports if at > since and r[0] == 0x4E and r[1]])
    w.rim.chip.pads[9] = w.rim.chip.pads[12] = 3900
    w.run(150)
    before, now = idle, controls_seen(w)
    pulled = [int.from_bytes(now[i:i + 2], "little") - int.from_bytes(before[i:i + 2], "little") for i in (21, 23)]
    lost = w.rim.chip.library.failed
    own = [v for name, v in seen.items() if name != "4.7"]         # SELECT opens the screen's mode, not a game button
    held = (ready and all(own) and len(set(own)) == len(own) and clicks == [[1], [1], [1], [1], [2]] and min(pulled) > 60_000
            and not lost and not w.world.missing)
    return judge("stock's rim program", "logic", held,
                 "Every button, paddle and dial of the rim's own program reaches the computer through stock's radio program and our main one. "
                 "One dial movement is one click.", w.world,
                 measured={"controls seen": f"{len(set(own))} of {len(own)}", "key presses per dial movement": str([len(c) for c in clicks]),
                           "messages without an answer": lost, "paddles pulled": str(pulled), "unlike the documents": odd(w)},
                 assumes=("A-06", "A-54"))


RUNS = {"stock-start": needs_file("stock starts", start),
        "stock-controls": needs_file("buttons, stock against ours", controls),
        "stock-panel": needs_file("our main program with stock's panel", mixed),
        "panel-left": needs_file("stock's main program with our panel", panel_left),
        "stock-force": needs_file("game force, stock against ours", force),
        "stock-install": needs_file("stock installed over ours", install),
        "stock-motor": needs_file("stock's motor program", motor),
        "stock-radio": needs_file("stock's radio program", radio),
        "stock-rim": needs_file("stock's rim program", rim)}
