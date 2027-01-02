"""Our own motor program on the simulated motor, alone and next to stock's. Simulation only.

    python -m openvelocity.vwheel generated/openfw own-motor own-motor-trouble own-wheel own-motor-compare --stock FILE

Only `own-motor-compare` needs a private file. The motor, its supply and its power stage are models, so nothing here
shows that this program is safe on a powered motor ([safety](docs/safety.md)).

`Bench` is the motor chip with motor, supply and someone's hands, and a voice in place of the main chip.
`compare` gives stock's program and ours the same messages and looks at the force each asks for, every millisecond.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable
import math
import multiprocessing
from typing import TYPE_CHECKING

from ..updater_sim import MOTOR, StockPackage
from .n32 import MAIN_LINK, StockMotor
from .parts import add_sum
from .physics import Hands, ThreePhase
from .verdict import BLOCKED, Result, judge
from .world import MS, US, World

if TYPE_CHECKING:
    from .scenarios import Lab

ASSUMES = ("A-37", "A-52", "A-53")

FAULTS = {"supply too low": 1, "supply too high": 2, "too much current": 4, "sensor": 8, "current sensor": 16, "cut off": 32}
WAITING, LEARNING, IDLE, TURNING_IN, SEARCHING, RUNNING = range(6)
ENDLESS = 0x7FFF


def le(*values: int) -> bytes:
    return b"".join((v & 0xFFFF).to_bytes(2, "little") for v in values)


def settings(offset: int = 0, rotation: int = 900, strength: int = 100, damper: int = 0, spring: int = 0) -> bytes:
    return add_sum(b"\x45\x01" + le(offset, rotation) + bytes([0, strength, 50, damper, spring]) + bytes(5))


def effect(slot: int, kind: int, duration: int = ENDLESS, gain: int = 255, axes: int = 4, towards: int = 64) -> bytes:
    return bytes([1, slot, kind]) + le(duration) + bytes(4) + bytes([gain, 1, axes, towards, 0])


def constant(slot: int, level: int) -> bytes:
    return bytes([5, slot]) + le(level)


def wave(slot: int, size: int, offset: int = 0, phase: int = 0, period: int = 100) -> bytes:
    return bytes([4, slot]) + le(size, offset, phase, period)


def condition(slot: int, middle: int, right: int, left: int, dead: int = 0) -> bytes:
    return bytes([3, slot, 0]) + le(middle, right, left, 10000, 10000, dead)


def play(slot: int, repeats: int = 1, how: int = 1) -> bytes:
    return bytes([10, slot, how, repeats])


FORGET = (b"\x0c\x04", b"\x0c\x06", b"\x0c\x01")


class Bench:
    def __init__(self, program: bytes, own: bool, *, calibrated: bool = True, hold: bool = True, strict: bool = True, plant: ThreePhase | None = None):
        self.world = World(0, 20 * US, strict)
        self.plant, self.hands = plant or ThreePhase(), Hands(600.0, 12.0) if hold else Hands()
        self.motor = StockMotor(self.world, program, self.plant, lambda: self.hands.torque(self.plant.angle, self.plant.speed), own)
        self.chip, self.own, self.counter = self.motor.chip, own, 0
        if calibrated:
            self.motor.calibrate()
        self.motor.main.sink = self.chip.usarts[MAIN_LINK].receive
        self.world.every(MS, self.coast)
        self.said: bytes | None = None
        self.moves: Callable[[float], float] | None = None    # where the hands hold the wheel, by time in s
        self.telling = False               # stock misses a message right behind another one
        self.since, self.zero = 0, 0.0     # zero: the center it found, which may be a turn away
        self.world.every(20 * MS, lambda: self.said and not self.telling and self.motor.main.send(self.said))

    def coast(self) -> None:
        self.motor.coast(MS)
        if self.moves:
            self.hands.aim = self.zero + self.moves((self.world.now - self.since) / MS / 1000)

    def run(self, ms: float) -> None:
        self.world.run(round(ms * MS))

    def start(self, limit_ms: int = 9000, soft: bool = True, **chosen: int) -> bool:
        """Find the center, as the main chip asks for it. True if it was found."""
        stiff, self.hands.stiffness, self.hands.damping = (self.hands.stiffness, self.hands.damping), 0.0, 0.0
        self.motor.power(True)
        self.run(30)
        for _ in range(limit_ms // 20):
            if self.motor.aligned:
                break
            self.motor.main.send(b"\x45\x0f\0\0")
            self.run(20)
        self.hands.stiffness, self.hands.damping = stiff
        self.zero = self.hands.aim = round(self.plant.angle / math.tau) * math.tau
        self.said = settings(**chosen)
        if soft:
            self.run(2100)
        return self.motor.aligned

    def tell(self, *messages: bytes) -> None:
        self.telling = True
        for message in messages:
            self.counter = self.counter % 255 + 1
            self.run(0.7)
            self.motor.main.send((b"\x1e\x03" + bytes([self.counter]) + message).ljust(24, b"\0"))
        self.run(0.3)
        self.telling = False

    def asked(self, ms: int) -> list[float]:
        found = []
        for _ in range(ms):
            self.run(1)
            found.append(self.motor.request)
        return found


def swing(size: float, hz: float) -> Callable[[float], float]:
    return lambda t: size * math.sin(2 * math.pi * hz * t)


# name: (ms to watch, settings, what the hands do, messages)
CASES: dict[str, tuple[int, dict, Callable[[float], float] | float, tuple[bytes, ...]]] = {
    # The sliders go first: once a game's effects were forgotten, stock leaves them off until it plays another (EV-371).
    "spring slider": (120, {"spring": 100}, 0.6, ()),
    "damper slider": (250, {"damper": 100}, swing(0.3, 4), ()),
    **{f"constant {level}": (60, {}, 0.0, (effect(1, 1), constant(1, level), play(1))) for level in (500, 2000, 5000, 8000, 10000, -5000, -10000)},
    "constant at strength 50": (60, {"strength": 50}, 0.0, (effect(1, 1), constant(1, 8000), play(1))),
    "constant at half gain": (60, {}, 0.0, (effect(1, 1, gain=128), constant(1, 8000), play(1))),
    "constant from the other side": (60, {}, 0.0, (effect(1, 1, towards=191), constant(1, 5000), play(1))),
    "constant from ahead": (60, {}, 0.0, (effect(1, 1, towards=0), constant(1, 5000), play(1))),
    "two constants": (60, {}, 0.0, (effect(1, 1), constant(1, 5000), play(1), effect(2, 1), constant(2, -2000), play(2))),
    "constant for 40 ms, twice": (150, {}, 0.0, (effect(1, 1, 40), constant(1, 5000), play(1, 2))),
    "constant that is stopped": (60, {}, 0.0, (effect(1, 1), constant(1, 5000), play(1), play(1, how=3))),
    "paused": (60, {}, 0.0, (effect(1, 1), constant(1, 5000), play(1), b"\x0c\x05")),
    "switched off": (60, {}, 0.0, (effect(1, 1), constant(1, 5000), play(1), b"\x0c\x02")),
    "ramp": (150, {}, 0.0, (effect(1, 2, 120), bytes([6, 1]) + le(-6000, 6000), play(1))),
    "square": (220, {}, 0.0, (effect(1, 3), wave(1, 3000), play(1))),
    "sine": (220, {}, 0.0, (effect(1, 4), wave(1, 6000), play(1))),
    "sine with offset and phase": (220, {}, 0.0, (effect(1, 4), wave(1, 4000, 1000, 9000, 80), play(1))),
    "triangle": (220, {}, 0.0, (effect(1, 5), wave(1, 6000), play(1))),
    "falling saw": (220, {}, 0.0, (effect(1, 6), wave(1, 6000), play(1))),
    "rising saw": (220, {}, 0.0, (effect(1, 7), wave(1, 6000), play(1))),
    "envelope": (160, {}, 0.0, (effect(1, 1, 120), bytes([2, 1]) + le(0, 0, 50, 50), constant(1, 6000), play(1))),
    "main chip's own force": (60, {"offset": -3000}, 0.0, ()),
    "game's spring": (120, {"spring": 100}, 0.6, (effect(1, 8), condition(1, 0, 8000, 8000), play(1))),
    "game's damper": (250, {"damper": 100}, swing(0.3, 4), (effect(1, 9), condition(1, 0, 10000, 10000), play(1))),
    "game's friction": (250, {"damper": 100}, swing(0.3, 4), (effect(1, 11), condition(1, 0, 10000, 10000), play(1))),
    "end stop, little": (120, {}, math.radians(450 + 12), ()),
    "end stop, far": (120, {}, -math.radians(450 + 30), ()),
    "smaller range": (120, {"rotation": 180}, math.radians(90 + 30), ()),
}
# Where ours does something else on purpose, and why.
ON_PURPOSE = {
    "switched off": "a game that switches the forces off gets none; stock goes on",
    "envelope": "a constant force rises and fades as the game asked; stock leaves that out",
    "sine with offset and phase": "a wave starts where the game said; stock takes the angle for another unit",
}
STEADY = 0.02     # share of full force that two settled forces may differ
MOVING = 0.05     # and two that change, on average


def watch(bench: Bench, names: Iterable[str] = CASES) -> dict[str, list[float]]:
    found = {}
    for name in names:
        ms, chosen, hands, messages = CASES[name]
        bench.tell(*FORGET)
        bench.moves, bench.hands.aim = None, bench.zero + (0.0 if callable(hands) else hands)
        bench.said = settings(**chosen)
        bench.run(2700 if "rotation" in chosen else 1000 if hands else 150)   # ours closes in slowly on a smaller range
        if callable(hands):
            bench.since, bench.moves = bench.world.now, hands
        bench.tell(*messages)
        found[name] = bench.asked(ms)
    return found


def differ(one: list[float], other: list[float]) -> tuple[float, float]:
    """How far two traces are apart: at their end, and on average, with up to 3 ms of shift allowed."""
    end = abs(sum(one[-10:]) - sum(other[-10:])) / 10
    mean = min(sum(abs(a - b) for a, b in zip(one[max(0, n):], other[max(0, -n):])) / (len(one) - abs(n)) for n in range(-3, 4))
    return end, mean



def alike(one: list[float], other: list[float]) -> bool:
    end, mean = differ(one, other)
    settled = max(one[-10:]) - min(one[-10:]) < STEADY          # a wave is never the same at its end: a shift of 1 ms shows
    return mean < MOVING and (not settled or end < STEADY)


# -- when something goes wrong --------------------------------------------------------------------------------
def quick(program: bytes, strict: bool = True) -> Bench:
    """Ours, standing just beside the center, so that it is ready within a second, with a game's force on it that is still rising."""
    b = Bench(program, True, strict=strict)
    b.plant.angle = 0.06
    b.start(1500, soft=False)
    b.tell(effect(1, 1), constant(1, 5000), play(1))
    b.run(200)
    return b


def main_goes_silent(b: Bench) -> dict[str, float]:
    b.said = None
    b.run(150)
    kept = b.motor.request
    b.run(110)
    gone = b.motor.request
    b.said = settings()
    b.run(60)
    return {"kept for a while": kept > 0.1, "after 0.26 s": gone, "0.06 s after it is back": b.motor.request}


def _reads(b: Bench, ms: int, *, volts: float | None = None, amps: float = 0.0) -> None:
    """Let the converters say something else than what the motor does."""
    def read() -> tuple[int, int, int]:
        one, two, supply = b.motor._currents()
        return max(0, one - round(amps / b.motor.FULL_SCALE * 2048)), two, supply if volts is None else round(volts / b.motor.SUPPLY_SCALE)
    b.chip.currents = read
    b.run(ms)


def supply_low(b: Bench) -> dict[str, float]:
    _reads(b, 25, volts=11.5)
    stage = b.chip.duties()
    _reads(b, 300)
    return {"off": stage is None, "stays off": b.chip.duties() is None}


def supply_high(b: Bench) -> dict[str, float]:
    _reads(b, 5, volts=51.0)
    burning = b.chip.brake
    _reads(b, 20, volts=51.0)
    off = b.chip.duties() is None
    _reads(b, 130)
    return {"burns off": burning > 0.8, "off": off, "on again when calm": b.chip.duties() is not None, "burning": b.chip.brake}


def supply_keeps_rising(b: Bench) -> dict[str, float]:
    for _ in range(10):
        _reads(b, 15, volts=51.0)
        _reads(b, 110)
    return {"stays off": b.chip.duties() is None}


def sensor_jumps(b: Bench) -> dict[str, float]:
    b.chip.sensor.stuck = (round(b.plant.angle / math.tau * 16384) + 5000) & 0x3FFF
    b.run(2)
    off = b.chip.duties() is None
    b.chip.sensor.stuck = None
    b.run(200)
    return {"off within 2 ms": off, "stays off": b.chip.duties() is None}


def sensor_silent(b: Bench) -> dict[str, float]:
    b.hands.aim += 2.0          # away from the reading 0 that a silent sensor gives
    b.run(300)
    b.chip.sensor.silent = True
    b.run(2)
    return {"off within 2 ms": b.chip.duties() is None}


def too_much_current(b: Bench) -> dict[str, float]:
    _reads(b, 20, amps=40.0)
    off = b.chip.duties() is None
    _reads(b, 200)
    return {"off": off, "stays off": b.chip.duties() is None}


def comparators(b: Bench) -> dict[str, float]:
    b.chip.trip()
    b.run(200)
    return {"stays off": b.chip.duties() is None}


# name: (what happens, what has to come of it, the fault bit)
def program_stops(b: Bench) -> dict[str, float]:
    """It stands still with the switches as they were. Only the watchdog can end that."""
    b.chip.hang()
    b.run(150)
    held = b.chip.duties() is not None
    b.run(60)
    return {"held until then": held, "off after 0.21 s": b.chip.duties() is None, "started again": b.chip.running}


TROUBLE = {
    "the program stops": (program_stops, {"held until then": True, "off after 0.21 s": True, "started again": True}, 0),
    "the main chip goes silent": (main_goes_silent, {"kept for a while": True, "after 0.26 s": 0.0}, 0),
    "the supply drops to 11.5 V": (supply_low, {"off": True, "stays off": True}, 1),
    "the supply rises to 51 V": (supply_high, {"burns off": True, "off": True, "on again when calm": True, "burning": 0.0}, 0),
    "the supply rises to 51 V ten times": (supply_keeps_rising, {"stays off": True}, 2),
    "the sensor jumps": (sensor_jumps, {"off within 2 ms": True, "stays off": True}, 8),
    "the sensor goes silent": (sensor_silent, {"off within 2 ms": True}, 8),
    "40 A is measured": (too_much_current, {"off": True, "stays off": True}, 4),
    "the chip's comparators trip": (comparators, {"stays off": True}, 32),
}


def trouble(b: Bench, name: str) -> tuple[bool, dict[str, object]]:
    """Whether our program did what it has to, and what was seen. Use `apart` to let several things happen to one `quick`."""
    happens, wanted, bit = TROUBLE[name]
    before = b.motor.request
    seen: dict[str, object] = dict(happens(b))
    good = all(abs(float(seen[k]) - float(v)) < 0.02 for k, v in wanted.items())   # type: ignore[arg-type]
    return before > 0.08 and good and b.motor.faults == bit, {"before": round(before, 3), **seen, "fault": b.motor.faults}


def apart(do: Callable[..., object], *given: object) -> object:
    """Do something to a copy of this process, so that what was prepared can be used again. Without `fork` it is done here."""
    if "fork" not in multiprocessing.get_all_start_methods():
        return do(*given)
    here, there = multiprocessing.Pipe()

    def run() -> None:
        try:
            there.send((True, do(*given)))
        except Exception as wrong:
            there.send((False, repr(wrong)))
    child = multiprocessing.get_context("fork").Process(target=run)
    child.start()
    there.close()
    try:
        well, what = here.recv()
    finally:
        child.join()
    if not well:
        raise AssertionError(what)
    return what


# -- the runs -------------------------------------------------------------------------------------------------
def _missing(name: str) -> Result:
    return Result(name, "logic", BLOCKED, "Needs our motor program: build it with openfw/build.py.")


def in_the_wheel(lab: Lab) -> Result:
    """Our motor program between our main and panel programs, and the stand-in in its place."""
    from .stock_runs import LEVELS, asked
    if not lab.own_motor:
        return _missing("our motor program")
    w = lab.wheel(motor_program=lab.own_motor, own_motor=True, hands=Hands(0.0, 0.0))
    began, saved = w.plant.angle, bytes(w.motor.chip.flash)
    ready = w.ready(9000)
    took, turned = w.world.now // MS, w.plant.angle - began
    real, buttons, kept = asked(w, 60) if ready else ([], {}, 1.0)
    other = lab.wheel()
    other.ready()
    stand_in, same, _ = asked(other, 60)
    held = (ready and all(abs(a - b) < 0.02 for a, b in zip(real, stand_in, strict=True)) and buttons == same and all(buttons.values())
            and kept == 0 and w.motor.faults == 0 and w.motor.chip.flash == saved and not w.world.missing and not w.world.misuse)
    return judge("our motor program", "logic", held,
                 "Our motor program finds the center, passes the panel's buttons on, and gives the forces our stand-in for stock gives. "
                 "With the link to the main chip cut it lets go, where stock keeps the force.", w.world,
                 measured={"ready after ms": took, "turns to find the center, rad": round(turned, 2),
                           "buttons": "as with the stand-in" if buttons == same else str(buttons), "game force at strength 50": str(LEVELS),
                           "the program asks for": str(real), "the stand-in asks for": str(stand_in),
                           "400 ms after the link is cut": round(kept, 3)}, assumes=ASSUMES)


def in_trouble(lab: Lab) -> Result:
    if not lab.own_motor:
        return _missing("our motor program in trouble")
    seen = {name: trouble(quick(lab.own_motor), name) for name in TROUBLE}
    return judge("our motor program in trouble", "logic", all(good for good, _ in seen.values()),
                 "Our motor program switches the motor off, or lets go, when the sensor, the supply, the current or the main chip fails.",
                 measured={name: str(what) for name, (_, what) in seen.items()}, assumes=ASSUMES)


def compare(lab: Lab) -> Result:
    """Every case in `CASES`, with stock's motor program and with ours."""
    if not lab.own_motor or not lab.stock:
        return Result("our motor program beside stock's", "logic", BLOCKED, "Needs our motor program and the owner's base file: --stock FILE.")
    traces = []
    for program, own in ((StockPackage(lab.stock).part(MOTOR), False), (lab.own_motor, True)):
        b = Bench(program, own, strict=own)
        if not b.start():
            return judge("our motor program beside stock's", "logic", False, "It never found the center.", b.world)
        traces.append(watch(b))
    unlike = [name for name in CASES if not alike(traces[0][name], traces[1][name])]
    return judge("our motor program beside stock's", "logic", unlike == [n for n in CASES if n in ON_PURPOSE] and not b.motor.faults,
                 "Given the same messages and the same hands, our program asks for the force stock's does, except where it differs on purpose.",
                 b.world, measured={"cases": len(CASES), "on purpose": ", ".join(ON_PURPOSE),
                                    "different": ", ".join(unlike) or "none"}, assumes=ASSUMES)


def everything(lab: Lab) -> Result:
    """Our programs on all six chips at once. Nobody else's code, and no stand-in for a chip we have a program for."""
    from .ch32 import PINS
    from .stock_runs import controls_seen
    name = "every chip ours"
    if not (lab.own_motor and lab.own_rim and lab.own_pedals and lab.radio):
        return Result(name, "logic", BLOCKED, "Needs all six of our programs: build them with openfw/build.py.")
    w = lab.wheel(motor_program=lab.own_motor, own_motor=True, hands=Hands(0.0, 0.0), radio_program=lab.radio, own_radio=True,
                  rim_program=lab.own_rim, own_rim=True, pedals_program=lab.own_pedals)
    from .pedals_runs import REST
    w.pedals.press(*REST)
    ready = w.ready(9000)
    w.hands.stiffness, w.hands.damping, w.hands.aim = 80.0, 2.0, w.plant.angle
    w.run(300)
    idle = controls_seen(w)

    def changes(do: Callable[[], None], undo: Callable[[], None]) -> bool:
        do()
        w.run(120)
        now = controls_seen(w)
        undo()
        w.run(120)
        return now != idle
    button = next(iter(PINS))
    reached = {"rim": changes(lambda: w.rim.press(button), w.rim.press),
               "pedals": changes(lambda: w.pedals.press(REST[0], REST[1], 3900), lambda: w.pedals.press(*REST)),
               "panel": changes(lambda: w.held.add("B1"), lambda: w.held.discard("B1"))}
    slot = w.start_constant(0)
    forces = []
    for level in (5000, -5000, 0):
        w.send(w.constant(slot, level))
        w.run(100)
        forces.append(round(w.motor.request, 3))
    held = (ready and all(reached.values()) and forces[0] > 0.05 and abs(forces[0] + forces[1]) < 0.01 and forces[2] == 0
            and w.motor.faults == 0 and not w.world.missing and not w.world.misuse)
    return judge(name, "logic", held,
                 "With our own programs on all six chips the wheel starts, finds its center, and a computer sees the rim, the pedals and "
                 "the panel and can push the wheel both ways.", w.world,
                 measured={"reach the computer": ", ".join(k for k, v in reached.items() if v), "force right, left, none": str(forces)}, assumes=ASSUMES)


RUNS = {"own-motor": in_the_wheel, "own-motor-trouble": in_trouble, "own-motor-compare": compare, "own-wheel": everything}
