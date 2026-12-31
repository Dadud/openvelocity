"""Hard hits and end stops on the motor and supply model alone, over many possible wheels.

The force requests follow the stock program's measured ones (EV-186, EV-190), with no program running.
These runs can only say "depends on ...": see docs/simulation/fidelity.md.
"""
from __future__ import annotations

from dataclasses import dataclass
import random

from .physics import RANGES, Hands, Plant, draw
from .verdict import Result, judge

STEP = 1e-4


@dataclass
class Hit:
    fault: str | None
    lowest: float     # supply volts
    highest: float
    fastest: float    # rad/s
    amps: float       # most the supply had to give
    plant: Plant


def hit(numbers: dict[str, float], levels: tuple[tuple[float, float], ...], *, hands: Hands | None = None,
        ramp: float = 0.0, seconds: float = 0.6, keep: bool = False) -> Hit:
    """Follow force levels (time, share of full) and report the worst moment. `ramp` is seconds per full change."""
    plant, hands = Plant(numbers, keep=keep), hands or Hands(40.0, 1.0)
    held = wanted = amps = fastest = 0.0
    for i in range(int(seconds / STEP)):
        now = i * STEP
        if i % 100 == 0:                                   # stock takes a new game force every 10 ms
            wanted = next((level for start, level in reversed(levels) if now >= start), 0.0)
        if i % 20 == 0:                                    # and works it out every 2 ms
            change = wanted - held
            held += max(-0.002 / ramp, min(0.002 / ramp, change)) if ramp else 0.84 * change
        plant.step(STEP, held * numbers["peak_torque"], hands.torque(plant.angle, plant.speed))
        amps, fastest = max(amps, plant.supply), max(fastest, abs(plant.speed))
        if keep and i % 5 == 0:
            plant.record()
    return Hit(plant.fault, plant.lowest, plant.highest, fastest, amps, plant)


WALL = ((0.05, 0.6), (0.3, -1.0))        # heavy load, then turned round (EV-190, EV-191)


def rank(rows: list[tuple[dict[str, float], bool]]) -> list[tuple[str, float]]:
    """How strongly each number separates faults from no faults: 0 not at all, 1 completely."""
    bad = [n for n, fault in rows if fault]
    good = [n for n, fault in rows if not fault]
    if not bad or not good:
        return []
    out = []
    for name in RANGES:
        wins = sum((b[name] > g[name]) + 0.5 * (b[name] == g[name]) for b in bad for g in good)
        out.append((name, abs(2 * wins / (len(bad) * len(good)) - 1)))
    return sorted(out, key=lambda item: -item[1])


def shut_off(seed: int = 0, wheels: int = 200, strength: float = 1.0, ramp: float = 0.0) -> Result:
    """Could a wall hit pull the supply down far enough to switch the wheel off?"""
    rng = random.Random(seed)
    levels = tuple((t, level * strength) for t, level in WALL)
    rows, lows = [], []
    for _ in range(wheels):
        numbers = draw(rng)
        result = hit(numbers, levels, ramp=ramp)
        rows.append((numbers, result.fault is not None))
        lows.append(result.lowest)
    faults = sum(fault for _, fault in rows)
    ranking = {f"weight of {name}": round(value, 2) for name, value in rank(rows)[:4]}
    text = (f"{faults} of {wheels} possible wheels switch off. "
            "Which one is real depends on numbers nobody has measured.")
    return judge("wall hit and the supply", "physics", None, text, assumes=("A-08", "A-09", "A-10", "A-34"),
                 measured={"switch off": faults, "wheels": wheels, "lowest volts": round(min(lows), 1), **ranking},
                 limits={"fault below volts": 12, "strength": strength, "ramp seconds": ramp})
