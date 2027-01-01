"""Motor, power supply, heat and a driver's hands. Equations are textbook; the numbers are not known.

Nothing here was measured on a VelocityOne Race. Each number is a range (`RANGES`) with its
source, and a result only counts if it holds across the ranges. The levels are kept apart, because
they are different things:

    game force -> requested torque -> current target -> motor current -> motor torque -> movement

The motor is one winding with the same power in and out as the real three (no torque ripple, no
switching noise, no magnetic saturation). The supply is a voltage behind a resistance that lets its
voltage fall once it reaches its current limit. No device access.
"""
from __future__ import annotations

from dataclasses import dataclass, field, fields
import math
import random


@dataclass(frozen=True)
class Range:
    low: float
    likely: float
    high: float
    unit: str
    basis: str


GUESS = "guess from similar motors"
RANGES = {
    "peak_torque": Range(6.0, 7.2, 7.5, "Nm", "7.2 Nm advertised, 6 Nm in the manual filed with the FCC (EV-222)"),
    "wheel_inertia": Range(0.012, 0.018, 0.031, "kg m2", "1.36 kg advertised, 0.15 m radius; share of mass at the edge guessed"),
    "rotor_inertia": Range(0.001, 0.003, 0.008, "kg m2", GUESS),
    "friction": Range(0.05, 0.15, 0.4, "Nm", GUESS),
    "damping": Range(0.002, 0.01, 0.04, "Nm s", GUESS),
    "torque_per_amp": Range(0.4, 0.7, 1.1, "Nm/A", GUESS),
    "resistance": Range(0.3, 0.8, 1.5, "ohm", GUESS),
    "inductance": Range(0.0004, 0.0012, 0.003, "H", GUESS),
    "supply_volts": Range(22.8, 24.0, 25.2, "V", "24 V adapter (EV-222); 5% either way guessed"),
    "supply_amps": Range(5.0, 6.0, 7.5, "A", "rated 5 A (EV-222); how far above that it gives in is a guess from similar adapters"),
    "supply_resistance": Range(0.05, 0.15, 0.4, "ohm", GUESS),
    "capacitance": Range(0.0005, 0.0015, 0.005, "F", GUESS),
    "other_load": Range(5.0, 10.0, 18.0, "W", "guess for display, lights and chips"),
    "brake_resistance": Range(4.0, 10.0, 25.0, "ohm", GUESS),
    "heat_capacity": Range(150.0, 350.0, 800.0, "J/K", GUESS),
    "heat_resistance": Range(1.0, 2.0, 4.0, "K/W", GUESS),
}
UNDERVOLT, OVERVOLT, BRAKE_ABOVE = 12.0, 45.0, 24.0   # read in the stock program, EV-181
FAULT_READINGS = 101
READING_S = 1 / 18_000                                 # how often it reads is inferred (A-34)
CHIPS_STOP = 6.0                                       # guess: below this the wheel's own 5 V fails


def typical() -> dict[str, float]:
    return {name: r.likely for name, r in RANGES.items()}


def draw(rng: random.Random) -> dict[str, float]:
    """One possible wheel: every number somewhere in its range."""
    return {name: rng.uniform(r.low, r.high) if r.low * 4 > r.high else math.exp(rng.uniform(math.log(r.low), math.log(r.high)))
            for name, r in RANGES.items()}


@dataclass
class Sample:
    time: float
    request: float     # Nm asked for
    target: float      # A, after the current limit and ramp
    current: float     # A
    torque: float      # Nm at the magnets
    angle: float       # rad
    speed: float       # rad/s
    volts: float       # supply rail
    supply_amps: float
    temperature: float # degrees C


@dataclass
class Plant:
    numbers: dict[str, float] = field(default_factory=typical)
    slew: float = 4.3e-3          # s; 90% of a step after 10 ms, as the stock current target does (EV-186)
    bandwidth: float = 3000.0     # rad/s of the current loop; guess
    angle: float = 0.0
    speed: float = 0.0
    temperature: float = 25.0
    keep: bool = True

    def __post_init__(self) -> None:
        self.time = self.current = self.target = self.torque = self.brake_joules = 0.0
        self.volts = self.numbers["supply_volts"]
        self.supply = 0.0
        self.low = self.high = 0.0
        self.fault: str | None = None
        self.lowest = self.highest = self.volts
        self.samples: list[Sample] = []
        self.request = 0.0

    @property
    def inertia(self) -> float:
        return self.numbers["wheel_inertia"] + self.numbers["rotor_inertia"]

    def step(self, dt: float, request: float, hands: float = 0.0, enabled: bool = True) -> None:
        """Advance by dt seconds (100 us or less). `request` is torque in Nm, `hands` what the driver adds."""
        n = self.numbers
        k = n["torque_per_amp"]
        self.request = request
        limit = n["peak_torque"] / k
        wanted = max(-limit, min(limit, request / k)) if enabled and not self.fault else 0.0
        self.target += (wanted - self.target) * (1 - math.exp(-dt / self.slew))
        back = k * self.speed
        resistance = n["resistance"] * (1 + 0.0039 * (self.temperature - 25))
        if enabled and not self.fault:
            drive = back + resistance * self.current + n["inductance"] * self.bandwidth * (self.target - self.current)
            drive = max(-self.volts, min(self.volts, drive))
            settle = math.exp(-dt * resistance / n["inductance"])
            steady = (drive - back) / resistance
            self.current = steady + (self.current - steady) * settle
        else:
            drive = self.current = 0.0   # switches open; what the real wheel does then is unknown
        self.torque = k * self.current

        self.after(dt, drive * self.current, resistance * self.current ** 2, hands,
                   1.0 if self.volts > BRAKE_ABOVE + 1.5 else 0.0)  # "24 plus a stored offset"; the offset is a guess

    def after(self, dt: float, power: float, heat: float, hands: float, brake_share: float) -> None:
        """What follows from the motor's torque and the electric power it took: movement, supply and heat."""
        n = self.numbers
        # movement; friction can stop the wheel but never push it
        push = self.torque + hands - n["damping"] * self.speed
        free = self.speed + push / self.inertia * dt
        drag = n["friction"] / self.inertia * dt
        self.speed = 0.0 if abs(free) <= drag else free - math.copysign(drag, free)
        self.angle += self.speed * dt

        # supply rail; when the motor is pushed back it feeds power into the capacitors
        power += n["other_load"]
        self.supply = max(0.0, min(n["supply_amps"], (n["supply_volts"] - self.volts) / n["supply_resistance"]))
        brake = self.volts / n["brake_resistance"] * brake_share
        self.brake_joules += self.volts * brake * dt
        flow = self.supply - brake - power / max(self.volts, 1.0)
        # implicit in the supply resistance, so small capacitors stay stable
        stiff = 1 / n["supply_resistance"] if 0 < self.supply < n["supply_amps"] else 0.0
        self.volts = max(0.0, self.volts + flow * dt / (n["capacitance"] + stiff * dt))
        self.lowest, self.highest = min(self.lowest, self.volts), max(self.highest, self.volts)
        self.low = self.low + dt if self.volts < UNDERVOLT else 0.0
        self.high = self.high + dt if self.volts > OVERVOLT else 0.0
        if not self.fault:
            hold = FAULT_READINGS * READING_S
            self.fault = ("supply too low" if self.low >= hold else "supply too high" if self.high >= hold
                          else "chips lose power" if self.volts < CHIPS_STOP else None)

        self.temperature += (heat - (self.temperature - 25) / n["heat_resistance"]) \
            / n["heat_capacity"] * dt
        self.time += dt

    def record(self) -> Sample:
        sample = Sample(self.time, self.request, self.target, self.current, self.torque, self.angle,
                        self.speed, self.volts, self.supply, self.temperature)
        if self.keep:
            self.samples.append(sample)
        return sample


@dataclass
class ThreePhase(Plant):
    """The same motor as three windings switched by a PWM stage, for a real motor program to control.

    Currents and voltages are kept in the rotor's frame, scaled so that power and the numbers in `RANGES` mean the
    same as in `Plant`: `current` is the part that makes torque, `field` the part along the magnets. Magnets of even
    strength round the turn, equal inductance in every direction and ideal switches are assumed.
    """
    pairs: int = 5            # pole pairs; the program's own default
    offset: float = 1.0       # rad, electrical: how the sensor happens to sit on the shaft
    field: float = 0.0        # A

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.numbers["torque_per_amp"] == RANGES["torque_per_amp"].likely:
            # 7600 is the most the program asks for: 9.56 A by its own factor (A-53), 11.7 A in our scaling
            self.numbers = {**self.numbers, "torque_per_amp": self.numbers["peak_torque"] / 11.7}

    @property
    def electrical(self) -> float:
        return self.pairs * self.angle + self.offset

    def drive(self, dt: float, duties: tuple[float, float, float] | None, hands: float, brake_share: float) -> None:
        """Advance by one PWM round. `duties` is None while every switch is open."""
        n, k = self.numbers, self.numbers["torque_per_amp"]
        resistance = n["resistance"] * (1 + 0.0039 * (self.temperature - 25))
        power = heat = 0.0
        if duties is None:
            self.current = self.field = 0.0      # the diodes end the current within a round or two; generating is not modelled
        else:
            a, b, c = (share * self.volts for share in duties)
            alpha, beta = (2 * a - b - c) / math.sqrt(6), (b - c) / math.sqrt(2)
            steps = 4
            for i in range(steps):
                angle = self.electrical + self.pairs * self.speed * dt * (i + 0.5) / steps
                turn, slow = self.pairs * self.speed, n["inductance"] * steps / dt + resistance
                along, across = (alpha * math.cos(angle) + beta * math.sin(angle), beta * math.cos(angle) - alpha * math.sin(angle))
                hold = n["inductance"] * steps / dt
                field = (hold * self.field + along + turn * n["inductance"] * self.current) / slow
                current = (hold * self.current + across - turn * n["inductance"] * self.field - k * self.speed) / slow
                self.field, self.current = field, current
                power += (along * field + across * current) / steps
                heat += resistance * (field ** 2 + current ** 2) / steps
        self.torque = k * self.current
        self.after(dt, power, heat, hands, brake_share)

    def phases(self) -> tuple[float, float, float]:
        """Current into each winding, A."""
        angle = self.electrical
        alpha = self.field * math.cos(angle) - self.current * math.sin(angle)
        beta = self.field * math.sin(angle) + self.current * math.cos(angle)
        a = alpha * math.sqrt(2 / 3)
        return a, -a / 2 + beta / math.sqrt(2), -a / 2 - beta / math.sqrt(2)


@dataclass
class Hands:
    """A driver as a spring and damper around the angle they want. Zero is hands off."""
    stiffness: float = 0.0   # Nm/rad
    damping: float = 0.0     # Nm s/rad
    aim: float = 0.0         # rad
    strongest: float = 15.0  # Nm

    def torque(self, angle: float, speed: float) -> float:
        push = self.stiffness * (self.aim - angle) - self.damping * speed
        return max(-self.strongest, min(self.strongest, push))


def columns() -> list[str]:
    return [f.name for f in fields(Sample)]
