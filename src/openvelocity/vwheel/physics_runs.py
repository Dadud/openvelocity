"""Hard hits and end stops on the motor and supply model alone, over many possible wheels.

The game's forces go through stock's measured curve and smoothing (EV-241), with no program running.
These runs can only say "depends on ...": see docs/simulation/fidelity.md.
"""
from __future__ import annotations

from dataclasses import dataclass
import random

from .parts import GAME_FULL, Smoothing, eased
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
        ramp: float = 0.0, strength: float = 1.0, seconds: float = 0.6, keep: bool = False) -> Hit:
    """Follow a game's force (time, share of full) and report the worst moment.

    `ramp` is seconds per full change on the game's side, `strength` the wheel's own slider.
    """
    plant, hands = Plant(numbers, keep=keep), hands or Hands(40.0, 1.0)
    smoothing, level = Smoothing(), 0.0
    held = amps = fastest = 0.0
    for i in range(int(seconds / STEP)):
        now = i * STEP
        if i % 10 == 0:                                    # stock takes the game's force every 1 ms
            change = next((to for start, to in reversed(levels) if now >= start), 0.0) - level
            level += max(-0.001 / ramp, min(0.001 / ramp, change)) if ramp else change
            held = max(-1.0, min(1.0, smoothing.step(eased(level)) * GAME_FULL * strength))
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
    rows, lows = [], []
    for _ in range(wheels):
        numbers = draw(rng)
        result = hit(numbers, WALL, ramp=ramp, strength=strength)
        rows.append((numbers, result.fault is not None))
        lows.append(result.lowest)
    faults = sum(fault for _, fault in rows)
    ranking = {f"weight of {name}": round(value, 2) for name, value in rank(rows)[:4]}
    text = (f"{faults} of {wheels} possible wheels switch off. "
            "Which one is real depends on numbers nobody has measured.")
    return judge("wall hit and the supply", "physics", None, text, assumes=("A-08", "A-09", "A-10", "A-34"),
                 measured={"switch off": faults, "wheels": wheels, "lowest volts": round(min(lows), 1), **ranking},
                 limits={"fault below volts": 12, "strength": strength, "ramp seconds": ramp})
