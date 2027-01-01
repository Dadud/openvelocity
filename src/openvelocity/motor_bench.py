"""Run a stock motor program's own force code on simulated game effects. No device access.

    python -m openvelocity.motor_bench BASE_FILE [BASE_FILE ...]

Each file is a stock base update file from your private archive. The tests are a quiet
straight followed by a hard kerb, and a heavy load followed by a wall: how far the
requested motor force jumps, and what a ramp on the game's side changes. Only the stock program runs here. There is no model of
the motor, the power supply or their limits, so a result says what the program asks for,
not what the wheel does.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
from pathlib import Path

from .thumb_sim import ThumbSim, load_words, to_float

BASE = 0x08006000
PART = slice(0x2C000, 0x39000)  # the motor program inside a base file
FULL = 7600                     # largest force the start-up code allows (EV-241)
TICKS = 2                       # the force loop runs on every second tick of 0.1 ms (EV-241)
PASS_MS = TICKS / 10
CURRENT_RATE = 18_000           # current steps a second, inferred from the settings
SCRATCH = 0x20005000


@dataclass(frozen=True)
class Build:
    name: str
    copies: tuple[tuple[int, int, int, int], ...]  # start-up copy: routine, from, to, size
    loop: int       # force loop
    effects: int    # adds up the playing effects
    current: int    # moves the current target towards the requested force
    report: int     # takes one game report
    create: int     # makes an effect slot
    message: int    # takes a message from the main chip
    checksum: int
    inbox: int      # where that message waits
    state: int      # the motor's structure
    heat: int       # averaged reading that scales the force
    relaxed: int | None  # set while the "relax when still" feature holds the force at 0


BUILDS = {
    "1.9.2": Build("1.9.2", ((0x08007278, 0x08011E18, 0x20000000, 0x76C),), 0x08009D1C, 0x08010C70,
                   0x080079EC, 0x0800CD68, 0x0801179C, 0x0800FEEC, 0x0800F128, 0x20000D1C,
                   0x20001C3C, 0x200001E8, 0x200001D3),
    "unlabeled": Build("unlabeled", ((0x08007278, 0x08011CE0, 0x20000000, 0x760),), 0x08009CEC, 0x08010B3C,
                       0x080079EC, 0x0800CC80, 0x08011668, 0x0800FE04, 0x0800F040, 0x20000D10,
                       0x20001C30, 0x200001E4, None),
}
SHA256 = {
    "babb8e5e814bec34057c7ed53f9b74c95409daff19c05b7656d1692a518bf940": "1.9.2",
    "edbc1741ef1a91cb57e27b4b24bd588d3bedef274b52dc28eef4fa04d2486e76": "unlabeled",
}


def _u16(value: int) -> bytes:
    return (value & 0xFFFF).to_bytes(2, "little")


def identify(program: bytes) -> Build:
    name = SHA256.get(hashlib.sha256(program).hexdigest())
    if name is None:
        raise ValueError("not a motor program this bench knows")
    return BUILDS[name]


class MotorBench:
    """One started motor chip with a constant-force effect playing at level 0."""

    def __init__(self, program: bytes, *, strength: int = 100, smoothing: int = 50):
        self.build = b = identify(program)
        self.sim = s = ThumbSim(program, BASE)
        load, store = s.read, s.write  # stock was built for unaligned access
        s.read = lambda a, n: load(a, n) if a % n == 0 else sum(load(a + i, 1) << 8 * i for i in range(n))
        s.write = lambda a, n, v: store(a, n, v) if a % n == 0 else [
            store(a + i, 1, v >> 8 * i & 0xFF) for i in range(n)][0]
        for routine, source, target, size in b.copies:
            s.call(routine, source, target, size)
        self.ticks = 30_000
        self.put(0x20000010, FULL)
        self.put(0x20000018, self.ticks)
        self.put(0x200001CD, 1, 1)  # drive on
        self.put(0x20000030, 1, 1)
        self.put(b.state + 0x150, 1500, 2)  # the start-up step limit for the current target
        self.put(b.heat, 3000)      # assumed: a cool wheel, no scaling
        for i in range(20):
            self.put((0x200007CC if b.relaxed else 0x200007C0) + 2 * i, 3000, 2)
        # The main chip's settings message: 900 degrees, then strength and smoothing.
        body = _u16(0x145) + bytes(2) + _u16(900) + bytes([0, strength, smoothing]) + bytes(7)
        load_words(s, b.inbox, body)
        load_words(s, b.inbox + 16, _u16(s.call(b.checksum, b.inbox, 16)))
        self.put(0x200000E8, 1, 1)
        s.call(b.message, limit=400_000)  # recalculates every filter
        assert self.get(0x312) == 900, "the settings message was not taken"
        load_words(s, SCRATCH, b"\x05\x01\0\0")
        s.call(b.create, SCRATCH)
        self.slot = s.read(0x20000179, 1)
        self.report(bytes([1, self.slot, 1]) + _u16(0x7FFF) + bytes(4) + bytes([255, 1, 4, 64, 0]) + bytes(4))
        self.level(0)
        self.report(bytes([10, self.slot, 1, 1]))

    def put(self, addr: int, value: int, size: int = 4) -> None:
        load_words(self.sim, addr, value.to_bytes(size, "little"))

    def get(self, offset: int) -> int:
        value = self.sim.read(self.build.state + offset, 2)
        return value - 0x10000 if value & 0x8000 else value

    def report(self, data: bytes) -> None:
        load_words(self.sim, SCRATCH, data.ljust(24, b"\0"))
        self.sim.call(self.build.report, SCRATCH)

    def level(self, value: int) -> None:
        """The game's constant force, -10000 to 10000."""
        self.report(bytes([5, self.slot]) + _u16(value))

    def tick(self) -> int:
        """One pass of the force loop. Returns the force it asks for."""
        self.ticks += TICKS
        self.put(0x20000018, self.ticks)
        self.sim.writes.clear()
        self.sim.call(self.build.loop)
        return self.get(0x14E)

    def effect_sum(self) -> float:
        """The summed game effects before filtering, worked out now."""
        self.sim.call(self.build.effects)
        return to_float(self.sim.read(0x20000160, 4))

    def current_step(self) -> int:
        """One step of the current loop, standing for 1/18000 second. Returns its target."""
        self.sim.writes.clear()
        self.sim.call(self.build.current, 0, self.build.state)
        return self.get(0x106)

    @property
    def relaxed(self) -> bool:
        return self.build.relaxed is not None and bool(self.sim.read(self.build.relaxed, 1))


@dataclass(frozen=True)
class Hit:
    before: int          # requested force on the straight
    relaxed: bool        # whether the relax feature was holding it at 0
    asked: list[int]     # requested force after each 0.2 ms pass
    target: list[int]    # current target after each 1/18000 s step

    @property
    def jump(self) -> int:
        """The largest change between two passes."""
        return max(abs(b - a) for a, b in zip([self.before, *self.asked], self.asked))

    @property
    def rise_ms(self) -> float:
        """Time until the current target has made 90% of its change."""
        start, change = self.target[0], self.target[-1] - self.target[0]
        return next(i for i, v in enumerate(self.target) if (v - start) / change >= 0.9) / CURRENT_RATE * 1000


def kerb_hit(program: bytes, *, straight: int = 0, kerb: int = 10_000, ramp_ms: float = 0,
             idle_ms: float = 150, hit_ms: float = 20) -> Hit:
    bench = MotorBench(program)
    bench.level(straight)
    for _ in range(round(idle_ms / PASS_MS)):
        bench.tick()
    before, relaxed = bench.get(0x14E), bench.relaxed
    asked: list[int] = []
    for _ in range(10):  # settle on the force before the hit
        bench.current_step()
    target = [bench.current_step()]
    steps = CURRENT_RATE * PASS_MS / 1000
    for i in range(round(hit_ms / PASS_MS)):
        part = min(1.0, (i + 1) * PASS_MS / ramp_ms) if ramp_ms else 1.0
        bench.level(int(straight + (kerb - straight) * part))
        asked.append(bench.tick())
        target += [bench.current_step() for _ in range(round((i + 1) * steps) - round(i * steps))]
    return Hit(before, relaxed, asked, target)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("files", nargs="+", type=Path)
    print("build         from     to  ramp  relaxed  force before  largest jump  90% after")
    for path in parser.parse_args().files:
        program = path.read_bytes()[PART]
        for start, end in ((0, 10_000), (70, 10_000), (6000, 10_000), (6000, -10_000)):
            for ramp in (0, 2, 5, 10, 20):
                hit = kerb_hit(program, straight=start, kerb=end, ramp_ms=ramp)
                print(f"{identify(program).name:<10} {start:>7} {end:>6}  {ramp:>2}ms  {'yes' if hit.relaxed else 'no':>7}"
                      f"  {hit.before / FULL:>11.1%}  {hit.jump / FULL:>11.1%}  {hit.rise_ms:>6.1f} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
