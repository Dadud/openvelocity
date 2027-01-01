"""The simulated motor chip and motor, without the stock program. The program itself is run in `test_vwheel_stock`."""
from __future__ import annotations

import math
import random

import pytest

from openvelocity.thumb_sim import SimError, asm, to_bits
from openvelocity.vwheel import blocks, n32
from openvelocity.vwheel.f103 import RCC
from openvelocity.vwheel.n32 import MotorProcessor, StockMotor
from openvelocity.vwheel.physics import ThreePhase, typical
from openvelocity.vwheel.world import MS, US, Unmodelled, World

APP, FLASH, ADC1, TIM1, SPI2, PORT_E = 0x08006000, 0x40022000, 0x40020800, 0x40012C00, 0x40003800, 0x40011800


def chip(**options) -> MotorProcessor:
    """A chip whose program only waits, and whose interrupts all wait too."""
    image = (0x20001000).to_bytes(4, "little") + (APP + 0x181).to_bytes(4, "little") * 95 + asm(0xE7FE)
    c = MotorProcessor(World(), image, **options)
    c.power()
    c.store(n32.CPACR, 4, 0xF << 20)
    c.vectors = APP
    return c


def test_random_float_and_wide_instructions_do_the_same_translated():
    rng, c, taken = random.Random(3), chip(), set()
    firsts = [*range(0xE890, 0xE8A0), *range(0xE8B0, 0xE8C0), *range(0xE900, 0xE930), *range(0xE940, 0xE960), *range(0xE9C0, 0xE9E0),
              *range(0xFB00, 0xFB20), *range(0xFA00, 0xFA10), *range(0xEE00, 0xEF00), *range(0xED00, 0xEDE0),
              *range(0xF300, 0xF310), *range(0xF320, 0xF330), *range(0xF380, 0xF390), *range(0xB400, 0xB600), *range(0xBC00, 0xBE00), *range(0x4700, 0x4780)]
    interesting = [to_bits(v) for v in (0.0, -0.0, 1.0, -2.5, 1e30, 1e-30, 32768.0)] + [0, 1, 0x80000000, 0xFFFFFFFF]
    for _ in range(25_000):
        op, second = rng.choice(firsts), rng.randrange(0x10000)
        if op >> 8 in (0xEE, 0xED):
            second = second & 0xF0FF | 0xA00
        c.flash[0x6200:0x6210] = b"".join(v.to_bytes(2, "little") for v in (op, second, *[0xBF00] * 6))
        c.cpu.forget()
        if (block := blocks.translate(c.cpu, APP + 0x200)) is None:
            continue
        registers = [rng.choice((rng.choice(interesting), rng.getrandbits(32), 0x20000000 + 4 * rng.randrange(0x3F00), APP + 0x301))
                     for _ in range(15)] + [APP + 0x200]
        registers[13] = 0x20000000 + 4 * rng.randrange(0x3F00)
        floats = [rng.choice((rng.choice(interesting), to_bits(rng.uniform(-100, 100)))) for _ in range(32)]
        flags, ram, ends = [rng.random() < 0.5 for _ in range(4)], rng.randbytes(256) * 576, []
        for quick in (True, False):
            u = c.cpu
            c.ram[:], u.r, u.s, (u.n, u.z, u.c, u.v) = ram, list(registers), list(floats), flags
            c.t, u.steps, u._it, u.floating, error = 0, 0, [], False, None
            try:
                if quick:
                    block[0](u, c, u.r, c.cost, *u.views)
                    did = u.steps
                else:
                    while u.steps < did:
                        u.step()
                        c.t += c.cost
            except (SimError, Unmodelled) as problem:
                error, did = type(problem), u.steps
            state = (u.steps, u.r[:15], u.s, u.n, u.z, u.c, u.v, u.fp_flags, u.floating, bytes(c.ram), error)
            ends.append(state if error else (*state, u.r[15], c.t))
        assert ends[0] == ends[1], (hex(op), hex(second))
        taken.add(op >> 4)
    assert len(taken) > 60


def test_an_interrupt_gives_the_float_registers_back():
    c = chip()
    u = c.cpu
    for uses in (True, False):
        u.r[13], u.r[15] = 0x20002000 - (4 if uses else 0), APP + 0x180
        before = [to_bits(i / 3) for i in range(32)]
        u.s, u.fp_flags, u.floating = list(before), (True, False, True, False), uses
        u.enabled.add(40)
        u.request(40)
        u.interrupt()
        assert u.r[14] == (0xFFFFFFE9 if uses else 0xFFFFFFF9) and not u.floating
        u.s[:16], u.fp_flags = [7] * 16, (False,) * 4
        u._jump(u.r[14])
        assert u.r[13] == 0x20002000 - (4 if uses else 0) and u.floating == uses
        assert (u.s == before and u.fp_flags == (True, False, True, False)) == uses   # unsaved ones are lost, as on a chip


def test_floats_need_their_unit_switched_on():
    c = chip()
    c.store(n32.CPACR, 4, 0)
    c.flash[0x6200:0x6204] = asm(0xEE30, 0x0A20)   # vadd.f32 s0, s0, s1
    c.cpu.r[15] = APP + 0x200
    with pytest.raises(SimError, match="no unit switched on"):
        c.cpu.step()


def running(c: MotorProcessor, duty: int = 2000) -> None:
    """Timer 1 and a converter as a motor program sets them up, at 144 MHz."""
    c.store(RCC, 4, 0x83 | 1 << 16)
    c.world.run(3 * MS)
    c.store(RCC + 4, 4, 1 << 16 | 1 << 27 | 1 << 18 | 4 << 11 | 4 << 8)
    c.store(RCC, 4, 0x83 | 1 << 16 | 1 << 24)
    c.world.run(MS)
    c.store(RCC + 4, 4, 1 << 16 | 1 << 27 | 1 << 18 | 4 << 11 | 4 << 8 | 2)
    c.store(RCC + 0x14, 4, 0xF003)
    c.store(RCC + 0x18, 4, 0x2BFD)
    c.store(RCC + 0x1C, 4, 1 << 14)
    for at, value in ((0x2C, 3999), (0x34, duty), (0x38, duty), (0x3C, duty), (0x20, 0x555), (0x44, 0x8000), (0, 0x21)):
        c.store(TIM1 + at, 4, value)


def test_the_motor_timer_goes_round_18000_times_a_second():
    c, seen = chip(), []
    c.pwm = lambda length, duties: seen.append((length, duties))
    running(c)
    assert c.hz == 144_000_000
    seen.clear()
    c.world.run(100 * MS)
    assert len(seen) == pytest.approx(144e6 / 7998 / 10, abs=2)
    assert seen[0][1] == pytest.approx((0.5, 0.5, 0.5), abs=1e-3)
    c.store(TIM1 + 0x44, 4, 0)            # outputs off: every switch open, which isn't the same as half and half
    assert c.duties() is None


def test_a_current_reading_waits_for_the_program_and_lateness_is_reported():
    c = chip()
    running(c)
    c.currents = lambda: (1000, 3000, 1425)
    for base in (ADC1, ADC1 + 0x400):
        c.store(base + 4, 4, 0x80)
        c.store(base + 8, 4, 0x8001)
    c.world.run(70 * US)
    assert (c.load(ADC1 + 0x3C, 4), c.load(ADC1 + 0x43C, 4), c.load(ADC1 + 0x40, 4)) == (1000, 3000, 1425)
    assert 16 + 18 in c.cpu.pending and not c.world.misuse
    c.world.run(60 * US)
    assert any("before the last was used" in what for what in c.world.misuse)
    for base in (ADC1, ADC1 + 0x400):
        c.store(base, 4, 0)
    assert 16 + 18 not in c.cpu.pending


def test_the_angle_comes_out_first_bit_first():
    c = chip()
    running(c)
    c.sensor.angle = lambda: 0x2A5B
    c.store(SPI2, 4, 0x24 | 1 << 6)
    c.store(PORT_E + 4, 4, 0x44444344)      # PE10 as an output
    got = []
    for level in (0x400, 0):
        c.store(PORT_E + 0xC, 4, level)
    for _ in range(4):
        c.store(SPI2 + 0xC, 4, 0xA0)
        c.world.run(10 * US)
        got.append(c.load(SPI2 + 0xC, 4))
    assert int.from_bytes(bytes(got[:3]), "big") >> 10 == 0x2A5B and got[3] == 0
    c.store(PORT_E + 0xC, 4, 0x400)
    c.store(SPI2 + 0xC, 4, 0xA0)
    assert c.load(SPI2 + 0xC, 4) == 0       # not selected


def test_flash_takes_whole_words_only():
    c = chip()
    c.store(RCC, 4, 0x83)
    for key in (0x45670123, 0xCDEF89AB):
        c.store(FLASH + 4, 4, key)
    c.store(FLASH + 16, 4, 1)
    c.store(0x0804F000, 2, 0x1234)
    assert c.world.misuse and c.flash[0x4F000:0x4F004] == b"\xff" * 4
    c.store(0x0804F000, 4, 0x12345678)
    assert c.flash[0x4F000:0x4F004] == bytes.fromhex("78563412")


# -- the motor ------------------------------------------------------------------------------------

def turned(plant: ThreePhase, field: float) -> tuple[float, float, float]:
    """Duties that point a small voltage along an electrical angle."""
    return tuple(0.5 + 0.1 * math.cos(field - math.tau * i / 3) for i in range(3))  # type: ignore[return-value]


def test_windings_at_rest_follow_ohms_law_and_their_time_constant():
    numbers = {**typical(), "friction": 50.0}        # held still
    p = ThreePhase(numbers, offset=0.3)
    d, dt = turned(p, 0.3 + math.pi / 2), 55.5e-6     # a quarter turn ahead of the magnets: all of it makes torque
    push = 0.1 * 24 * math.sqrt(1.5)
    tau = numbers["inductance"] / numbers["resistance"]
    for _ in range(round(tau / dt)):
        p.drive(dt, d, 0.0, 0.0)
    assert p.current == pytest.approx(push / numbers["resistance"] * (1 - math.exp(-1)), rel=0.02)
    for _ in range(round(8 * tau / dt)):
        p.drive(dt, d, 0.0, 0.0)
    assert p.current == pytest.approx(push / numbers["resistance"], rel=0.02) and abs(p.field) < 1e-6
    assert sum(p.phases()) == pytest.approx(0, abs=1e-9) and p.angle == 0
    assert sum(i * i for i in p.phases()) == pytest.approx(p.current ** 2)    # the scaling keeps the power


def test_a_field_that_stands_still_pulls_the_magnets_to_it():
    p = ThreePhase({**typical(), "friction": 0.01, "damping": 0.3}, offset=1.0)
    for _ in range(40_000):
        p.drive(55.5e-6, turned(p, 2.0), 0.0, 0.0)
    assert p.electrical == pytest.approx(2.0, abs=0.05) and abs(p.speed) < 0.01


def test_what_goes_in_comes_out_as_work_heat_and_stored_energy():
    p = ThreePhase({**typical(), "friction": 1e-9, "damping": 0.0, "other_load": 0.0})
    given, spent, work, dt, real = 0.0, 0.0, 0.0, 20e-6, p.after
    def count(step, power, heat, hands, brake):  # noqa: E306
        nonlocal given, spent, work
        given, spent = given + power * step, spent + heat * step
        real(step, power, heat, hands, brake)
        work += p.torque * p.speed * step
    p.after = count  # type: ignore[method-assign]
    for _ in range(5000):
        p.drive(dt, turned(p, p.electrical + math.pi / 2), 0.0, 0.0)
    stored = p.numbers["inductance"] / 2 * (p.current ** 2 + p.field ** 2)
    assert p.speed > 1 and given == pytest.approx(spent + work + stored, rel=0.02)
    assert p.inertia * p.speed ** 2 / 2 == pytest.approx(work, rel=0.02)


def test_the_chip_sees_the_currents_the_motor_has():
    w = World()
    p = ThreePhase(offset=0.0)
    m = StockMotor(w, chip().image, p)
    assert m._currents()[:2] == (2048, 2048) and m._currents()[2] == pytest.approx(24 / 69 * 4096, abs=1)
    p.current = 11.7        # full force: 9.56 A in a phase at its highest, 7600 in the program's units
    _, b, c = p.phases()
    highest = max(abs(x) for x in (b, c, b + c))
    assert highest <= 9.56 and (2048 - m._currents()[0]) * 16 == pytest.approx(b / 41.2 * 32768, abs=16)
