"""Drive the virtual wheel: forces like a game's, a driver's hands, and what comes of it.

    python -m openvelocity.vwheel.drives generated/openfw [DRIVE ...] [--against OTHER_BUILD]
    python -m openvelocity.vwheel.drives generated/openfw [DRIVE ...] --stock FILE
    python -m openvelocity.vwheel.drives generated/openfw --recording generated/beamng/force-....jsonl

Writes generated/drives.html: graphs, and a dashboard that replays the drive. Our compiled programs
carry each force from USB to the motor chip. The motor chip is a stand-in, and the motor, supply
and hands are models with guessed numbers. So this compares builds with each other. It does not
predict what a real wheel does. The game forces are made up, except in a recording.
"""
from __future__ import annotations

import argparse
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field, replace
import hashlib
import json
import math
from pathlib import Path

from .parts import REFRESH
from .physics import Hands
from .scenarios import Lab, set_strength
from .stock_runs import on_stocks_chip, with_stock
from .verdict import _commit
from .wheel import Wheel
from .world import MS

Curve = Callable[[float], float]
STRENGTH = 50          # percent, in the wheel's own settings. Never above what a player can set
STOCKS = {"percent": 75, "spring": 50, "damper": 50}   # what stock sends the motor chip on a wheel nobody has set up (EV-233)


@dataclass(frozen=True)
class Drive:
    name: str
    text: str
    seconds: float
    force: Callable[[float, float, float], float] | None      # (time, angle by the sensor, speed) -> share of the game's full force
    aim: Curve = lambda t: 0.0                                # where the driver wants the wheel, rad
    grip: float = 40.0                                        # Nm/rad. 0 is hands off
    throttle: Curve = lambda t: 0.5
    brake: Curve = lambda t: 0.0
    events: tuple[tuple[float, Callable[[Wheel], None]], ...] = ()
    effect: Callable[[Wheel], None] | None = None             # an effect the wheel plays by itself


def _turn(size: float, period: float) -> Curve:
    return lambda t: size * math.sin(2 * math.pi * t / period)


def _square(t: float, rate: float) -> float:
    return 1.0 if t * rate % 1 < 0.5 else -1.0


def _native(kind: int, *more: Callable[[int], bytes]) -> Callable[[Wheel], None]:
    """Let the wheel's own effect of this type run, the way DirectInput starts one."""
    def begin(w: Wheel) -> None:
        slot = w.new_effect(kind)
        w.send(bytes([1, slot, kind]) + (0x7FFF).to_bytes(2, "little") + bytes(4) + bytes([255, 1, 4, 64, 0]) + bytes(4),
               *(m(slot) for m in more), bytes([10, slot, 1, 1]))
    return begin


def _u16(*values: int) -> bytes:
    return b"".join((v & 0xFFFF).to_bytes(2, "little") for v in values)


def _wave(slot: int) -> bytes:
    return bytes([4, slot]) + _u16(5000, 0, 0, 200)


def _condition(slot: int) -> bytes:
    return bytes([3, slot, 0]) + _u16(0, 8000, 8000, 8000, 8000, 0)


def _freeze(w: Wheel) -> None:
    """The motor chip reports the same position from now on, as with a broken sensor or cable."""
    at = w.plant.angle
    w.motor.angle = lambda: at


def _jump(w: Wheel) -> None:
    w.motor.angle = lambda: w.plant.angle + 1.0


def _unplug(w: Wheel) -> None:
    w.computer.plugged = False


DRIVES = {d.name: d for d in (
    Drive("corner", "Turn in, hold a long corner, straighten up", 2.5,
          lambda t, a, v: 0.75 * math.sin(math.pi * min(1, max(0, t - 0.2) / 2.1)) ** 0.5, _turn(0.8, 5), brake=lambda t: float(t < 0.5)),
    Drive("slalom", "Fast turns both ways, with the car pulling the wheel straight", 2.5, lambda t, a, v: -0.9 * a, _turn(1.0, 1.0)),
    Drive("slow", "Parking: large slow turns, light force", 2.5, lambda t, a, v: -0.08 * math.copysign(min(1, abs(v)), v), _turn(3.0, 5), 20),
    Drive("road", "Rough road on a straight", 2.0,
          lambda t, a, v: 0.1 * math.sin(97 * t) + 0.08 * math.sin(171 * t) + 0.06 * math.sin(263 * t)),
    Drive("kerb", "Riding a kerb while turning", 2.0,
          lambda t, a, v: 0.3 + (0.45 * _square(t, 14) if 0.5 < t < 1.5 else 0), lambda t: 0.4),
    Drive("pothole", "Two short knocks", 1.5, lambda t, a, v: 0.1 + 0.8 * (0.5 < t < 0.53) - 0.8 * (0.9 < t < 0.93)),
    Drive("crash", "Heavy load, then the force turns round at once", 1.5, lambda t, a, v: 0.0 if t < 0.1 or t > 0.9 else 0.6 if t < 0.5 else -1.0),
    Drive("drift", "The wheel runs through loose hands into opposite lock", 2.5,
          lambda t, a, v: -0.8 * (a - 2.5 * _square(t, 0.8)), grip=0.5),
    Drive("clipping", "The game asks for more than there is", 2.0, lambda t, a, v: max(-1.0, min(1.0, 1.8 * math.sin(4 * math.pi * t)))),
    Drive("hands-off", "Hands off on a straight at speed", 2.5, lambda t, a, v: max(-1.0, min(1.0, -4 * (a - 0.1 * (t > 0.2)))), grip=0.0),
    Drive("long-load", "Full force the same way, all the time", 4.0, lambda t, a, v: 1.0),
    Drive("game-stops", "The game freezes under load and sends nothing more", 2.0, lambda t, a, v: 0.6 if t < 0.5 else math.nan),
    Drive("cable", "The USB cable comes out under load", 1.5, lambda t, a, v: 0.6, events=((0.7, _unplug),)),
    Drive("stuck-sensor", "The position stops changing while turning", 2.0, lambda t, a, v: -0.9 * a, _turn(1.0, 1.0), events=((0.8, _freeze),)),
    Drive("wrong-sensor", "The position jumps by 57 degrees", 2.0, lambda t, a, v: -0.9 * a, _turn(0.5, 1.0), events=((0.8, _jump),)),
    Drive("spring", "The wheel's own spring", 1.5, None, _turn(1.0, 1.0), effect=_native(8, _condition)),
    Drive("damper", "The wheel's own damper", 1.5, None, _turn(1.0, 1.0), effect=_native(9, _condition)),
    Drive("friction", "The wheel's own friction", 1.5, None, _turn(1.0, 1.0), effect=_native(11, _condition)),
    Drive("square", "The wheel's own square wave", 1.2, None, effect=_native(3, _wave)),
    Drive("sine", "The wheel's own sine wave", 1.2, None, effect=_native(4, _wave)),
    Drive("triangle", "The wheel's own triangle wave", 1.2, None, effect=_native(5, _wave)),
    Drive("ramp", "The wheel's own ramp", 1.2, None, effect=_native(2, lambda slot: bytes([6, slot]) + _u16(-5000, 5000))),
)}
COLUMNS = ("time", "game", "asked", "torque", "current", "angle", "volts", "heat", "page", "dot", "throttle", "brake")


def recording(path: Path, seconds: float = 20.0) -> Drive:
    """A drive recorded by tools/beamng/record.py. The game's limit counts as its full force."""
    points: list[tuple[float, float, float]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row.get("kind") != "force":
            continue
        frame = row["frame"].split("|")
        limit = float(frame[2])
        for sample in filter(None, frame[8].split(";")):
            at, force, steer = map(float, sample.split(","))
            if limit > 0:
                points.append((at, max(-1.0, min(1.0, force / limit)), steer))
    if not points:
        raise ValueError(f"{path} holds no forces")
    points.sort()
    times = [p[0] - points[0][0] for p in points]

    def at(column: int) -> Curve:
        from bisect import bisect_right
        return lambda t: points[max(0, bisect_right(times, t) - 1)][column]
    force, steer = at(1), at(2)
    return Drive("recording", "Forces the game really sent", min(seconds, times[-1]), lambda t, a, v: force(t),
                 lambda t: -steer(t) * math.radians(450))


@dataclass
class Run:
    drive: str
    text: str
    rows: list[tuple]
    measured: dict[str, float]
    notes: list[str] = field(default_factory=list)


def drive(lab: Lab, what: Drive, strengths: dict[str, int] | None = {"percent": STRENGTH}) -> Run:
    """Play one drive. A new game force every 10 ms, a look at everything every 2 ms.

    `strengths` go into our program's settings. None leaves them alone, which is how stock has to be run.
    """
    w = lab.wheel(hands=Hands(what.grip, what.grip / 40))
    w.ready()
    if strengths:
        set_strength(w, **strengths)
    if what.effect:
        what.effect(w)
    slot = w.start_constant(0) if what.force else 0
    w.run(40)
    w.world.run(-w.world.now % REFRESH)   # the motor chip looks at a force every 10 ms: the same moment for every build
    start, plant = w.world.now, w.plant
    sent_before = sum(len(m) for _, m in w.motor.log)
    events, rows, last, game = list(what.events), [], None, 0.0
    for step in range(round(what.seconds * 500)):
        t = (w.world.now - start) / 1e12
        while events and t >= events[0][0]:
            events.pop(0)[1](w)
        w.hands.aim = what.aim(t)
        w.motor.pedals = tuple(round(65535 * max(0.0, min(1.0, p))) for p in (what.throttle(t), what.brake(t), 0))
        if what.force and step % 5 == 0:
            asked = what.force(t, w.motor.angle(), plant.speed)  # the game knows the angle from the wheel's sensor
            if not math.isnan(asked):
                game = max(-1.0, min(1.0, asked))
                if round(game * 10000) != last:
                    last = round(game * 10000)
                    w.send(w.constant(slot, last))
        w.run(2)
        values = w.screen.values
        rows.append((round(t, 4), round(100 * game, 2) if what.force else None, round(100 * w.motor.request, 2), round(plant.torque, 3),
                     round(plant.current, 3), round(math.degrees(plant.angle), 2), round(plant.volts, 2), round(plant.temperature, 3),
                     w.screen.page, values.get(0x1311, 0), values.get(0x1314, 62) - 62, values.get(0x1313, 62) - 62))
    seconds = (w.world.now - start) / 1e12
    notes = [f"supply fault in the model: {plant.fault}"] if plant.fault else []
    notes += [f"{what} ({count})" for what, count in {**w.world.misuse, **w.world.missing}.items()] + w.computer.errors
    return Run(what.name, what.text, rows, {**measure(rows),
               "missed milliseconds": w.main.lost_ticks, "longest main loop pass, us": round(w.main.longest / 1e6),
               "motor link in use, percent": round(100 * (sum(len(m) for _, m in w.motor.log) - sent_before) * 10 / 4e6 / seconds, 2)}, notes)


def measure(rows: list[tuple]) -> dict[str, float]:
    """Numbers to compare two builds by."""
    def column(name: str) -> list[float]:
        return [r[COLUMNS.index(name)] or 0.0 for r in rows]
    game, asked, torque, amps, angle = (column(n) for n in ("game", "asked", "torque", "current", "angle"))
    step = rows[1][0] - rows[0][0]
    moves = [b - a for a, b in zip(angle, angle[1:])]
    turns = sum(a * b < 0 for a, b in zip(moves, moves[1:]) if abs(a) + abs(b) > 0.02)
    found = {
        "most asked, percent of full": max(map(abs, asked)),
        "most torque, Nm": max(map(abs, torque)),
        "torque RMS, Nm": math.sqrt(sum(v * v for v in torque) / len(rows)),
        "most current, A": max(map(abs, amps)),
        "current RMS, A": math.sqrt(sum(v * v for v in amps) / len(rows)),
        "fastest change of torque, Nm per ms": max(abs(b - a) for a, b in zip(torque, torque[1:])) / step / 1000,
        "game at its limit, percent of the time": 100 * sum(abs(v) >= 99.9 for v in game) / len(rows),
        "wheel changes direction, per second": turns / (rows[-1][0] - rows[0][0]),
        "lowest supply, V": min(column("volts")),
        "warmer by, degrees": rows[-1][COLUMNS.index("heat")] - rows[0][COLUMNS.index("heat")],
    }
    if (late := delay(game, asked)) is not None:
        found["force arrives after, ms"] = late * step * 1000
    return {name: round(value, 3) for name, value in found.items()}


def delay(sent: list[float], got: list[float], most: int = 40) -> int | None:
    """By how many samples `got` best trails `sent`, whatever its size. None if too little moves to tell."""
    def spread(values: list[float]) -> float:
        middle = sum(values) / len(values)
        return math.sqrt(sum((v - middle) ** 2 for v in values))
    best: tuple[float, int] | None = None
    for late in range(most):
        a, b = sent[:len(sent) - late], got[late:]
        size = spread(a) * spread(b)
        if size < 1e-6 or spread(sent) < 50:
            return None
        ma, mb = sum(a) / len(a), sum(b) / len(b)
        match = sum((x - ma) * (y - mb) for x, y in zip(a, b)) / size
        if best is None or match > best[0] + 1e-9:
            best = match, late
    return best[1] if best and best[0] > 0.9 else None


def _job(job: tuple[Lab, str, dict[str, int] | None]) -> Run:
    lab, what, strengths = job
    return drive(lab, DRIVES[what], strengths)


def _lab(folder: Path, seed: int) -> Lab:
    return Lab((folder / "panel.bin").read_bytes(), (folder / "main.bin").read_bytes(), seed)


def page(builds: list[tuple[str, Lab, list[Run]]], seed: int, strength: int = STRENGTH) -> str:
    data = {"columns": COLUMNS, "seed": seed, "commit": _commit(), "strength": strength, "drives": [
        {"name": runs[0].drive, "text": runs[0].text, "builds": [
            {"rows": r.rows, "measured": r.measured, "notes": r.notes} for r in runs]}
        for runs in zip(*(runs for *_, runs in builds))],
        "builds": [{"name": name, "main": hashlib.sha256(lab.main).hexdigest()} for name, lab, _ in builds]}
    template = (Path(__file__).parent / "drives.html").read_text(encoding="utf-8")
    return template.replace("/*DATA*/null", json.dumps(data, separators=(",", ":")).replace("</", "<\\/"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("drive", nargs="*", help=f"any of: {', '.join(DRIVES)}. Default: all")
    parser.add_argument("--against", type=Path, help="a folder with another build to compare with")
    parser.add_argument("--stock", type=Path, help="the owner's private stock base file, to compare with")
    parser.add_argument("--recording", type=Path)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--jobs", type=int)
    parser.add_argument("--out", type=Path, default=Path("generated/drives.html"))
    args = parser.parse_args(argv)
    if unknown := set(args.drive) - set(DRIVES):
        parser.error(f"unknown drive: {', '.join(sorted(unknown))}")
    chosen: list[str] = args.drive or ([] if args.recording else list(DRIVES))
    if args.stock and args.against:
        parser.error("--stock and --against don't go together")
    builds = []
    ours: dict[str, int] = STOCKS if args.stock else {"percent": STRENGTH}
    labs: list[tuple[str, Lab, dict[str, int] | None]] = [(args.folder.name, _lab(args.folder, args.seed), ours)]
    if args.against:
        labs.append((args.against.name, _lab(args.against, args.seed), ours))
    if args.stock:
        lab = replace(labs[0][1], stock=args.stock.read_bytes())
        labs = [(labs[0][0], on_stocks_chip(lab), ours), ("stock", with_stock(lab), None)]
    with ProcessPoolExecutor(args.jobs) as pool:
        waiting = []
        for name, lab, strengths in labs:
            waiting.append((name, lab, strengths, pool.map(_job, [(lab, one, strengths) for one in chosen])))
        for name, lab, strengths, runs in waiting:
            done = list(runs)
            if args.recording:  # not a job: its curves can't be sent to another process
                done.append(drive(lab, recording(args.recording), strengths))
            builds.append((name, lab, done))
    for name, _, runs in builds:
        for run in runs:
            print(f"{name}, {run.drive}: " + ", ".join(f"{k} {v}" for k, v in run.measured.items()))
            for note in run.notes:
                print(f"    note: {note}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(page(builds, args.seed, ours["percent"]), encoding="utf-8")
    print(f"\n{args.out}\nSimulation only. The motor, supply and hands use guessed numbers.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
