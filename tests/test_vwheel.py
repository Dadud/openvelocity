"""The virtual wheel: does the chip model keep its own rules, is the physics right, do our programs work on it?"""
from dataclasses import replace
import json
import math
import os
from pathlib import Path
import random
import subprocess
import sys

import pytest

from openvelocity import installer, real_link
from openvelocity.installer import NO_ANSWERS, Installer, InstallError
from openvelocity.thumb_sim import SimError, asm
from openvelocity.updater_sim import ENTER_BOOT_PACKET, FINISH_PACKET, MAIN, Loader, boot_packet_erase, safe_plan, unfilled
from openvelocity.vwheel import blocks, clone, coverage, drives, f103, install, faults, physics, physics_runs, scenarios, verdict
from openvelocity.vwheel.f103 import APP, SECOND, Chip
from openvelocity.vwheel.loader import NOTE, Updater
from openvelocity.vwheel.parts import SOFT_START, MotorChip, Port, Screen, Wire, add_sum, join
from openvelocity.vwheel.world import MS, US, Unmodelled, World
from openvelocity.vwheel.wheel import decode_lights

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "openfw"))
from build import build, find_tool  # noqa: E402

RCC, FLASH, GPIOB, USART2 = 0x40021000, 0x40022000, 0x40010C00, 0x40004400


def chip(world=None, **options) -> Chip:
    """A chip whose program does nothing, so a test can use its registers directly."""
    image = (0x20001000).to_bytes(4, "little") + (APP + 9).to_bytes(4, "little") + asm(0xE7FE)
    c = Chip(world or World(), "test", image, dirty=False, **options)
    c.power()
    return c


# -- translated runs of instructions must be the plain ones, only faster ------------------------


def test_random_instructions_do_the_same_translated():
    """Any encoding `blocks` takes on, from random registers and flags, against one step at a time."""
    rng, c, taken = random.Random(7), chip(), set()
    c.cpu.unaligned = True
    for _ in range(60_000):
        op = rng.choice((0xF8DF, 0xF85F)) if rng.random() < 0.01 else rng.randrange(0x10000)  # words near the program
        if op >> 11 >= 0b11101 and op >> 9 not in (0b1110101, 0b1111100) and op >> 11 != 0b11110:
            continue
        c.flash[0x10100:0x10110] = b"".join(v.to_bytes(2, "little") for v in (op, *(rng.randrange(0x10000) for _ in range(7))))
        c.cpu.forget()
        if (block := blocks.translate(c.cpu, APP + 0x100)) is None:
            continue
        registers = [rng.choice((0, 1, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF, rng.getrandbits(32), 0x20000000 + rng.randrange(0xFF00)))
                     for _ in range(15)] + [APP + 0x100]
        flags, ram, ends = [rng.random() < 0.5 for _ in range(4)], rng.randbytes(256) * 256, []
        for quick in (True, False):
            u = c.cpu
            c.ram[:], u.r, (u.n, u.z, u.c, u.v) = ram, list(registers), flags
            c.t, u.steps, u._it, error = 0, 0, [], None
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
            state = (u.steps, u.r[:15], u.n, u.z, u.c, u.v, bytes(c.ram), error)
            ends.append(state if error else (*state, u.r[15], c.t))
        assert ends[0] == ends[1], hex(op)
        taken.add(op >> 8)
    assert len(taken) > 200  # of 256 first bytes, less what is left to `core`


def test_a_write_to_flash_takes_as_long_translated():
    """The processor stands still while flash is written. The random test above leaves flash locked."""
    ends = []
    for quick in (True, False):
        c = chip()
        c.cpu.quick = quick
        c.flash[0x10100:0x10108] = asm(0x8001, 0x3201, 0x3201, 0xE7FE)  # strh r1, [r0]; adds r2, #1, twice; b .
        c.store(RCC, 4, 0x83)
        c.store(FLASH + 4, 4, 0x45670123)
        c.store(FLASH + 4, 4, 0xCDEF89AB)
        c.store(FLASH + 16, 4, 1)
        c.cpu.r[0], c.cpu.r[1], c.cpu.r[2], c.cpu.r[15] = APP + 0x400, 0x1234, 0, APP + 0x100
        start = c.t
        c.run(start + 100 * US)
        ends.append((c.t - start, c.cpu.steps, c.cpu.r[:], bytes(c.flash)))
        assert c.flash[0x10400:0x10402] == b"\x34\x12" and c.cpu.r[2] == 2 and not c.world.misuse
        assert c.cpu.steps < 100 * US / c.cost / 2  # it stood still for more than half of the time
    assert ends[0] == ends[1]


def test_a_whole_wheel_runs_the_same_translated(lab):
    def play(quick: bool) -> list:
        w, seen = lab.wheel(), []
        for one in (w.main, w.panel):
            one.cpu.quick = quick
        w.ready()
        scenarios.set_strength(w, 40)  # makes the main program write flash
        slot = w.start_constant(3000)
        w.held.add("B1")
        for _ in range(3):
            w.run(20)
            w.send(w.constant(slot, -2000))
            for one in (w.main, w.panel):
                u = one.cpu
                seen.append((one.t, u.steps, u.r[:], u.n, u.z, u.c, u.v, bytes(one.ram), bytes(one.flash), one.longest))
        return seen
    assert play(True) == play(False)


# -- the clock and the chip -------------------------------------------------------------------


def test_events_happen_in_order_and_chips_stay_together():
    world = World(quantum=5 * US)
    a, b = chip(world), chip(world, cpi=2.3)
    seen = []
    for when in (30, 10, 20):
        world.at(when * US, lambda when=when: seen.append((when, a.t, b.t)))
    world.run(100 * US)
    assert [s[0] for s in seen] == [10, 20, 30]
    assert all(abs(t - when * US) < 6 * US for when, *times in seen for t in times)
    assert world.now == 100 * US


def test_unknown_hardware_stops_the_run_and_is_never_silently_zero():
    c = chip()
    with pytest.raises(Unmodelled, match="0x40013000"):
        c.load(0x40013000, 4)
    with pytest.raises(Unmodelled):
        c.store(0x40013000, 4, 1)
    loose = chip(World(strict=False))
    assert loose.load(0x40013000, 4) == 0
    result = verdict.judge("x", "logic", True, "", loose.world)
    assert result.status == verdict.UNSUPPORTED and "0x40013000" in result.problems[0]


def test_a_program_that_runs_away_is_caught():
    c = chip()
    c.cpu.r[15] = APP - 0x100
    with pytest.raises(SimError, match="outside its program"):
        c.world.run(MS)


def test_a_peripheral_without_its_clock_does_not_answer():
    c = chip()
    c.store(GPIOB + 12, 4, 0xFFFF)
    assert c.load(GPIOB + 12, 4) == 0 and len(c.world.misuse) == 2
    c.store(RCC + 0x18, 4, 1 << 3)
    c.store(GPIOB + 12, 4, 0xFFFF)
    assert c.load(GPIOB + 12, 4) == 0xFFFF and len(c.world.misuse) == 2


def test_clock_start_takes_time_and_a_dead_crystal_never_does():
    for crystal in (True, False):
        c = chip(crystal=crystal)
        c.store(RCC, 4, 1 | 1 << 16)
        assert not c.load(RCC, 4) >> 17 & 1
        c.world.run(3 * MS)
        assert c.load(RCC, 4) >> 17 & 1 == crystal


def test_flash_needs_unlocking_erasing_and_time():
    c = chip()
    where = 0x0803E000
    c.store(where, 2, 0x1234)
    assert c.flash[0x3E000:0x3E002] == b"\xff\xff" and c.world.misuse
    c.world.misuse.clear()
    for key in (0x45670123, 0xCDEF89AB):
        c.store(FLASH + 4, 4, key)
    c.store(FLASH + 16, 4, 1)
    before = c.t
    c.store(where, 2, 0x1234)
    assert c.flash[0x3E000:0x3E002] == b"\x34\x12" and 40 * US <= c.t - before <= 70 * US and not c.world.misuse
    c.store(where, 2, 0x5678)  # not erased
    assert c.flash[0x3E000:0x3E002] == b"\x34\x12" and c.world.misuse
    c.store(FLASH + 16, 4, 2)
    c.store(FLASH + 20, 4, where)
    before = c.t
    c.store(FLASH + 16, 4, 0x42)
    assert c.flash[0x3E000:0x3E800] == b"\xff" * 0x800 and 20 * MS <= c.t - before <= 40 * MS


@pytest.mark.parametrize("lsi", [30_000, 40_000, 60_000])
def test_watchdog_restarts_a_silent_program(lsi):
    c = chip(lsi=lsi, cpi=50)  # nothing to run, so slow is fine
    for at, value in ((0, 0x5555), (4, 3), (8, 0x7FF), (0, 0xAAAA), (0, 0xCCCC)):
        c.store(0x40003000 + at, 4, value)
    c.world.run(1200 * MS)
    if lsi < 60_000:
        assert len(c.resets) == 1
        c.store(0x40003000, 4, 0xAAAA)
    c.world.run(2300 * MS)
    due = 2048 * 32 / lsi * 1000 + (1200 if lsi < 60_000 else 0)
    when, why = c.resets[1]
    assert why == "watchdog" and when / MS == pytest.approx(due, abs=1)


def serial(c: Chip, divider: int):
    c.store(RCC + 0x18, 4, 1 << 2)
    c.store(RCC + 0x1C, 4, 1 << 17)
    c.store(0x40010800, 4, 0x44444B44)
    c.store(USART2 + 8, 4, divider)
    c.store(USART2 + 12, 4, 0x200C)
    return c.usarts[USART2]


def test_serial_bytes_take_their_time_and_need_the_right_speed():
    c = chip()
    usart, got = serial(c, 69), []  # 8 MHz / 69 = 115942 baud
    usart.sinks.append(lambda byte, baud, when: got.append((byte, baud, when)))
    start = c.t
    c.store(USART2 + 4, 4, 0x41)
    c.world.run(MS)
    byte, baud, when = got[0]
    assert byte == 0x41 and when - start == pytest.approx(10 * SECOND / baud, rel=0.01)
    usart.receive(0x41, 115_200)
    assert c.load(USART2, 4) & 0x20 and c.load(USART2 + 4, 4) == 0x41 and not c.world.misuse
    usart.receive(0x41, 460_800)
    assert c.load(USART2 + 4, 4) != 0x41 and c.world.misuse


def test_an_unread_byte_blocks_the_line_until_it_is_cleared():
    c = chip()
    usart = serial(c, 69)
    for byte in (1, 2, 3):
        usart.receive(byte, 115_942)
    assert c.load(USART2, 4) & 0x28 == 0x28 and c.load(USART2 + 4, 4) == 1
    usart.receive(4, 115_942)
    assert not c.load(USART2, 4) & 8 and c.load(USART2 + 4, 4) == 4


def test_a_cut_during_an_erase_leaves_rubbish():
    c = chip()
    c.world.run(MS)
    c.flash[0x3E000:0x3E800] = bytes(0x800)
    for key in (0x45670123, 0xCDEF89AB):
        c.store(FLASH + 4, 4, key)
    for at, value in ((16, 2), (20, 0x0803E000), (16, 0x42)):
        c.store(FLASH + at, 4, value)
    c.world.run(MS)
    c.power(False)
    assert c.flash[0x3E000:0x3E800] not in (bytes(0x800), b"\xff" * 0x800)


# -- wires and stand-ins ------------------------------------------------------------------------


def test_wire_faults_are_counted_and_repeatable():
    def play(seed):
        world, got = World(seed), []
        wire = Wire(world, lambda byte, baud, when: got.append(byte), lose=0.1, flip=0.1, delay=5 * US, jitter=20 * US)
        for i in range(300):
            world.at(i * 10 * US, lambda i=i: wire(i & 0xFF, 9600, world.now))
        world.run(10 * MS)
        return got, wire.lost, wire.flipped
    got, lost, flipped = play(1)
    assert play(1) == (got, lost, flipped) != play(2)
    assert len(got) == 300 - lost and lost > 10 and flipped > 10


def test_motor_stand_in_follows_the_documented_messages():
    world = World()
    motor, heard = MotorChip(world, aligns_in=10 * MS), []
    main = Port(world, 4_000_000, heard.append)
    main.sink, motor.main.sink = motor.main.receive, main.receive
    motor.power(True)
    main.send(b"\x45\x0f\0\0")
    world.run(20 * MS)
    status = heard[-1]
    assert len(status) == 30 and status[2] == 0x20 and add_sum(status[:28]) == status
    main.send(add_sum(b"\x45\x01" + bytes(2) + (900).to_bytes(2, "little") + bytes([0, 100]) + bytes(8)))
    world.run(MS)
    for n, body in enumerate((bytes([1, 1, 1, 0xFF, 0x7F, 0, 0, 0, 0, 255]), bytes([5, 1, 0x10, 0x27]), bytes([10, 1, 1, 1])), 1):
        main.send(b"\x1e\x03" + bytes([n]) + body.ljust(21, b"\0"))
        world.run(5 * MS)
    assert b"".join(heard).count(b"\x1e\x03\0") == 3  # they may follow a status without a pause
    world.run(30 * MS)
    assert motor.request == pytest.approx(0.891 / 3, abs=0.01)
    world.run(SOFT_START)
    assert motor.request == pytest.approx(0.891, abs=0.005)


# What stock's own motor program asked for in the same place, in units of its limit of 7600 (EV-241, EV-242)
STRAIGHT = {1000: 1014, 2500: 2538, 5000: 5076, 7500: 5922, 10000: 6770, -10000: -6770}
RESPONSE = (3054, 3503, 3795, 3924, 3938, 3890, 3821, 3753, 3696, 3651)      # each ms after -4000 became 10000


class Played:
    """The stand-in alone, at a strength of 50 unless told otherwise, with the shaft where the test puts it."""

    def __init__(self, force=50, spring=0, damper=0, rotation=900):
        self.world, self.turn, self.speed = World(), 0.0, 0.0
        self.motor = m = MotorChip(self.world)
        m.angle, m.speed = lambda: self.turn, lambda: self.speed
        m.power(True)
        m._found()
        m.settings = b"\x45\x01\0\0" + rotation.to_bytes(2, "little") + bytes([0, force, 100, damper, spring]) + bytes(5)
        self.world.run(SOFT_START)

    def effect(self, kind, *body, slot=1, gain=255):
        self.motor.act(bytes([1, slot, kind, 0xFF, 0x7F, 0, 0, 0, 0, gain]).ljust(21, b"\0"))
        number = {1: 5, 2: 6}.get(kind, 4 if kind < 8 else 3)
        self.motor.act((bytes([number, slot]) + b"".join(v.to_bytes(2, "little", signed=v < 0) for v in body)).ljust(21, b"\0"))
        self.motor.act(bytes([10, slot, 1, 1]).ljust(21, b"\0"))
        return self

    def condition(self, kind, size):
        self.motor.act(bytes([1, 1, kind, 0xFF, 0x7F, 0, 0, 0, 0, 255]).ljust(21, b"\0"))
        self.motor.act((bytes([3, 1, 0]) + bytes(2) + size.to_bytes(2, "little") * 2 + (10000).to_bytes(2, "little") * 2).ljust(21, b"\0"))
        self.motor.act(bytes([10, 1, 1, 1]).ljust(21, b"\0"))
        return self

    def asked(self, ms=400, full=False):
        self.world.run(ms * MS)
        return self.motor.request * 7600 / (1 if full else self.motor.settings[7] / 100)


def test_the_stand_in_pushes_as_hard_as_stocks_motor_program():
    for level, stock in STRAIGHT.items():
        assert Played().effect(1, level).asked() == pytest.approx(stock, rel=0.01)
    assert Played().effect(2, 2500, 2500).asked() == pytest.approx(1692, rel=0.01)          # a ramp has no curve
    assert Played().effect(3, 1000, 0, 0, 10000).asked() == pytest.approx(1354, rel=0.01)   # a square wave is doubled
    assert Played().effect(3, 4000, 3000, 0, 10000).asked(full=True) == pytest.approx(6773, rel=0.01)   # its offset four times over
    assert Played(100).effect(3, 10000, 0, 0, 10000).asked(full=True) == 7600
    assert Played().effect(1, 10000, gain=128).asked() == pytest.approx(5088, rel=0.01)     # its own gain comes before the curve
    quiet = Played().effect(1, 10000)
    quiet.motor.act(bytes([13, 10]).ljust(21, b"\0"))
    assert quiet.asked() == pytest.approx(6770, rel=0.01)                                  # the game's overall gain does nothing


def test_the_stand_in_answers_a_change_as_stock_does():
    p = Played().effect(1, -4000)
    p.asked()
    p.effect(1, 10000)
    got = [p.asked(1, full=True) for _ in RESPONSE]
    assert got == pytest.approx(RESPONSE, abs=60)


def test_springs_and_drag_follow_stocks_sliders():
    def at(angle, speed, p):
        p.turn, p.speed = angle, speed
        return p.asked()
    assert at(1, 0, Played(spring=100)) == pytest.approx(-3870, rel=0.01)
    assert at(1, 0, Played(spring=100, rotation=360)) == pytest.approx(-3870, rel=0.01)
    assert at(3, 0, Played(spring=100)) == pytest.approx(-6460, rel=0.01)
    assert at(1, 0, Played(spring=100).condition(8, 10000)) == pytest.approx(-861, rel=0.02)   # the game's replaces the slider's
    assert at(1, 0, Played(spring=100, rotation=360).condition(8, 10000)) == pytest.approx(-2145, rel=0.02)
    assert at(1, 0, Played().condition(8, 10000)) == 0                                         # and needs the slider
    for kind, size, stock in ((9, 0, -496), (9, 10000, -614), (11, 10000, -353), (10, 10000, -496)):
        assert at(0, 4, Played(100, damper=100).condition(kind, size)) == pytest.approx(stock, rel=0.02)


def test_a_weak_force_is_dropped_while_the_wheel_stands_still():
    p = Played().effect(1, 2000)
    p.asked()
    assert p.effect(1, 140).asked(90, full=True) > 60 and p.asked(60) == 0
    assert p.effect(1, 500).asked() == 0 and p.effect(1, 700).asked() > 650


def test_display_stand_in_ignores_what_a_panel_would():
    world = World()
    screen, heard = Screen(world), []
    port = Port(world, 460_800, heard.append)
    port.sink, screen.port.sink, screen.on = screen.port.receive, port.receive, True
    port.send(bytes.fromhex("5aa507820084 5a01000b".replace(" ", "")))
    world.run(5 * MS)
    port.send(b"\x5a\xa5\x09\x82\x00")
    world.run(5 * MS)
    port.send(bytes.fromhex("5aa504830080 02".replace(" ", "")))
    world.run(5 * MS)
    assert screen.page == 11 and screen.ignored == 1 and heard[0][:7] == bytes.fromhex("5aa50883008002")


def test_light_pulses_outside_the_limits_are_refused():
    one, zero = 58, 25
    bits = bytes([zero] * 8 + [one] * 8 + [zero] * 8 + [0] * 40)
    assert decode_lights(bits, 1_250_000) == bytes([255, 0, 0])
    with pytest.raises(ValueError):
        decode_lights(bytes([42] * 24), 1_250_000)


# -- physics: compared with formulas, not with itself ---------------------------------------------


def quiet(**changes) -> dict:
    return {**physics.typical(), "friction": 0.0, "damping": 0.0, "other_load": 0.0, **changes}


def test_stalled_motor_gives_the_torque_asked_for():
    plant = physics.Plant(quiet())
    for _ in range(3000):
        plant.speed = 0.0
        plant.step(1e-4, 3.0)
    assert plant.torque == pytest.approx(3.0, rel=0.01)
    n = plant.numbers
    amps = 3.0 / n["torque_per_amp"]
    assert plant.volts * plant.supply == pytest.approx(amps ** 2 * n["resistance"], rel=0.03)


def test_free_wheel_speeds_up_as_newton_says():
    plant = physics.Plant(quiet(supply_amps=50.0))
    for _ in range(1000):
        plant.step(1e-4, 0.5)
    start = plant.speed
    for _ in range(500):
        plant.step(1e-4, 0.5)
    assert (plant.speed - start) / 0.05 == pytest.approx(0.5 / plant.inertia, rel=0.02)


def test_friction_stops_the_wheel_and_never_drives_it():
    plant = physics.Plant({**physics.typical(), "damping": 0.0})
    plant.speed = 5.0
    distance = plant.inertia * 25 / 2 / plant.numbers["friction"]
    for _ in range(20_000):
        plant.step(1e-4, 0.0, enabled=False)
    assert plant.speed == 0 and plant.angle == pytest.approx(distance, rel=0.01)


def test_energy_is_not_created():
    """Everything the supply and the driver put in has to be somewhere, within 3%."""
    n = {**physics.typical(), "supply_amps": 20.0}
    plant, hands, put_in, used = physics.Plant(n), physics.Hands(20.0, 0.5), 0.0, 0.0
    start = 0.5 * n["capacitance"] * plant.volts ** 2
    for i in range(20_000):
        push, speed, amps = hands.torque(plant.angle, plant.speed), plant.speed, plant.current
        plant.step(1e-4 / 2, 4.0 * math.sin(i / 300), push)
        speed, amps = (speed + plant.speed) / 2, (amps + plant.current) / 2
        put_in += (plant.volts * plant.supply + push * speed) * 5e-5
        used += (n["resistance"] * (1 + 0.0039 * (plant.temperature - 25)) * amps ** 2 + n["other_load"]
                 + n["damping"] * speed ** 2 + n["friction"] * abs(speed)) * 5e-5
    stored = (0.5 * plant.inertia * plant.speed ** 2 + 0.5 * n["inductance"] * plant.current ** 2
              + 0.5 * n["capacitance"] * plant.volts ** 2 - start)
    assert put_in > 10 and put_in == pytest.approx(used + stored + plant.brake_joules, rel=0.03)


def test_smaller_steps_do_not_change_a_hard_hit(monkeypatch):
    coarse = physics_runs.hit(physics.typical() | {"supply_amps": 9.0}, physics_runs.WALL)
    plant = physics.Plant(physics.typical() | {"supply_amps": 9.0}, keep=False)
    hands, held, wanted, fastest = physics.Hands(40.0, 1.0), 0.0, 0.0, 0.0
    for i in range(24_000):
        now = i * 2.5e-5
        if i % 400 == 0:
            wanted = 0.0 if now < 0.05 else 0.6 if now < 0.3 else -1.0
        if i % 80 == 0:
            held += 0.84 * (wanted - held)
        plant.step(2.5e-5, held * plant.numbers["peak_torque"], hands.torque(plant.angle, plant.speed))
        fastest = max(fastest, abs(plant.speed))
    assert coarse.fault == plant.fault
    assert coarse.fastest == pytest.approx(fastest, rel=0.03) and coarse.lowest == pytest.approx(plant.lowest, rel=0.03)


def test_total_inertia_and_the_drivers_push():
    n = physics.typical()
    assert physics.Plant(n).inertia == n["wheel_inertia"] + n["rotor_inertia"] > n["wheel_inertia"]
    hands = physics.Hands(stiffness=10.0, damping=2.0, aim=0.5, strongest=4.0)
    assert hands.torque(0.3, 0.25) == pytest.approx(10 * 0.2 - 2 * 0.25)
    assert hands.torque(-5, 0) == 4.0 and hands.torque(5, 0) == -4.0


def test_a_push_reaches_the_speed_where_damping_and_friction_balance_it():
    n = {**physics.typical(), "damping": 0.5, "friction": 0.2}
    plant = physics.Plant(n)
    for _ in range(20_000):
        plant.step(1e-4, 5.0, 1.0, enabled=False)
    assert plant.current == 0 and plant.speed == pytest.approx((1.0 - 0.2) / 0.5, rel=0.01)


def test_a_step_is_90_percent_there_after_10_ms():
    """What the stock program asked for when it was run (EV-186)."""
    plant = physics.Plant(quiet())
    for i in range(100):
        plant.speed = 0.0
        plant.step(1e-4, 3.0)
        assert 0 < plant.target * plant.numbers["torque_per_amp"] < 3.0 and (i < 5 or plant.target > before), i
        before = plant.target
    assert plant.target * plant.numbers["torque_per_amp"] == pytest.approx(2.7, abs=0.03)


def test_the_motor_heats_up_to_where_losses_balance():
    n = {**quiet(), "heat_capacity": 0.5, "heat_resistance": 1.0}
    plant, amps = physics.Plant(n), 2.0 / n["torque_per_amp"]
    for _ in range(60_000):
        plant.speed = 0.0
        plant.step(1e-4, 2.0)
    cold = n["resistance"] * amps ** 2
    assert 0.0039 * cold < 0.9  # or it would run away
    assert plant.temperature - 25 == pytest.approx(cold / (1 - 0.0039 * cold), rel=0.02)


@pytest.mark.parametrize("volts, fault", [(11.5, "supply too low"), (13.0, None), (46.0, None)])
def test_a_bad_supply_counts_only_after_101_readings(volts, fault):
    plant = physics.Plant({**quiet(), "supply_volts": volts, "brake_resistance": 1e9, "other_load": 0.0})
    plant.step(1e-5, 0.0)
    for _ in range(round(100 / 18_000 * 1e5) - 1):
        plant.step(1e-5, 0.0)
    assert plant.fault is None
    for _ in range(8):
        plant.step(1e-5, 1.0)
    assert plant.fault == fault
    plant.step(1e-5, 1.0)
    assert (plant.current == 0) == bool(fault)


def test_the_brake_burns_what_a_pushed_motor_feeds_back():
    n = {**quiet(), "supply_volts": 24.0, "brake_resistance": 4.0}
    plant = physics.Plant(n)
    plant.volts = 60.0  # as if just fed back
    for _ in range(1000):
        plant.step(1e-5, 0.0)
    assert plant.volts == pytest.approx(48, abs=0.2)
    assert plant.brake_joules == pytest.approx(0.5 * n["capacitance"] * (60.0 ** 2 - 48 ** 2), rel=0.05)


def test_every_number_has_a_range_and_a_source():
    for name, r in physics.RANGES.items():
        assert r.low < r.likely < r.high and r.basis, name
    drawn = [physics.draw(random.Random(i)) for i in range(50)]
    assert all(physics.RANGES[k].low <= v <= physics.RANGES[k].high for d in drawn for k, v in d.items())


# -- what a result may claim ------------------------------------------------------------------------


def test_verdicts():
    world = World(strict=False)
    judge = verdict.judge
    assert judge("x", "logic", True, "", world).status == verdict.PASS
    assert judge("x", "logic", None, "", world).status == verdict.INCONCLUSIVE
    assert judge("x", "physics", True, "", world).status == verdict.INCONCLUSIVE  # the numbers are guesses
    world.misuse["bad"] += 1
    assert judge("x", "logic", True, "", world).status == verdict.FAIL
    world.lacks("DAC")
    assert judge("x", "logic", True, "", world).status == verdict.UNSUPPORTED
    with pytest.raises(ValueError):
        judge("x", "safety", True, "")


def test_wall_hit_depends_on_unknown_numbers():
    result = physics_runs.shut_off(seed=3, wheels=60)
    assert result.status == verdict.INCONCLUSIVE and 0 < result.measured["switch off"] < 60
    assert physics_runs.shut_off(seed=3, wheels=60) == result


# -- our compiled programs ------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def lab(tmp_path_factory):
    if not find_tool("arm-none-eabi-gcc"):
        pytest.skip("arm-none-eabi-gcc not installed")
    out = tmp_path_factory.mktemp("vwheel")
    return scenarios.Lab(*(build(name, out).read_bytes() for name in ("panel", "main")))


PASSING = ("start", "controls", "delay", "unplug", "stuck", "stuck-forgetful", "power-cut", "no-crystal", "clock")


@pytest.mark.parametrize("name", PASSING)
def test_scenario(lab, name):
    result = scenarios.SCENARIOS[name](lab)
    assert result.status == verdict.PASS, result


def test_the_rim_gets_its_color_and_is_switched_off(lab):
    """The same messages at the same pace as stock's main program sends (EV-374)."""
    w, heard = lab.wheel(), []
    w.main.usarts[0x40004800].sinks.append(lambda data, baud, end: heard.append((end, data, baud, w.motor.on)))
    assert w.ready()
    w.held.add("POWER")
    w.run(3300)
    messages = [b"".join(d if isinstance(d, bytes) else bytes([d]) for _, d, _, _ in heard)]
    color, off = bytes.fromhex("240f0201eaea0055").ljust(20, b"\0"), bytes.fromhex("240101010000270000000000")
    count = messages[0].count(color)
    assert messages[0] == color * count + off
    assert all(on for _, _, _, on in heard) and not w.motor.on       # before the radio loses its power
    assert (heard[-1][0] - heard[0][0]) / MS / count == pytest.approx(5, abs=0.1)


def test_the_app_changes_settings_on_our_firmware_the_way_it_does_on_a_real_wheel(lab):
    """The connection made for Windows, on the virtual wheel: our compiled program takes them, and keeps them after a restart."""
    from dataclasses import replace

    from openvelocity.open_wheel import SettingsStore
    from openvelocity.real_link import WheelSettings
    from openvelocity.vwheel.install import VirtualBus, switch_on
    w = lab.wheel()
    w.ready()
    store = SettingsStore(WheelSettings(VirtualBus(w)))
    firmware, now = store.load()
    wanted = replace(now.with_profile(0, force=60, spring=10, damper=40), brightness=50)
    assert str(firmware).startswith("OpenVelocity") and store.save(wanted, now) == wanted
    w.run(3000)
    w.power(False).run(200)
    w.power(True)
    w.ready()
    assert store.load()[1] == wanted


def test_noise_can_change_a_force_because_stocks_message_has_no_check(lab):
    """A known weakness of the stock link, kept visible. It fails the day the model or the link changes."""
    result = scenarios.SCENARIOS["noise"](lab)
    assert result.status == verdict.FAIL and result.measured["wrong forces taken"] and not result.problems


def test_a_force_damaged_on_the_way_does_not_stay(lab):
    w = lab.wheel()
    w.ready()
    slot = w.full_force().start_constant(3000)
    w.run(60)
    for wrong in (-9000, 9000):  # as if a message had arrived damaged, and the game then stays quiet
        w.motor.effects[slot]["constant"] = wrong
        assert w.until(lambda: w.motor.effects[slot]["constant"] == 3000, 100)
    w.send(bytes([10, slot, 3, 0])).run(60)  # the repeats don't bring a stopped force back
    w.run(200)
    assert abs(w.motor.request) < 1e-6


def test_slow_instructions_leave_room(lab):
    """The average cost of an instruction is a guess. Even at 2.5 clocks each no millisecond is missed."""
    w = lab.wheel(cpi=2.5)
    assert w.ready() and not w.main.lost_ticks and w.main.longest < 500 * US
    assert w.lights and set(w.lights[0][1]) == {0, 40}, "green for the first second (EV-385)"
    w.run(1200)
    assert set(w.lights[-1][1]) == {0}


def test_a_hang_holds_a_force_for_under_300_ms_even_with_the_slowest_watchdog(lab):
    result = scenarios.stuck(scenarios.Lab(lab.panel, lab.main, options={"lsi": 30_000}))
    assert result.status == verdict.PASS and result.measured["force held for ms"] > 200, result


@pytest.mark.parametrize("crystal", [True, False])
def test_the_fastest_watchdog_never_bites_a_healthy_program(lab, monkeypatch, crystal):
    """Fastest watchdog clock, slowest flash and slowest instructions the data sheet and our guess allow."""
    monkeypatch.setattr(f103, "PROGRAM", 70 * US)
    monkeypatch.setattr(f103, "ERASE", 40 * MS)
    w = lab.wheel(lsi=60_000, cpi=2.5, crystal=crystal)
    w.start()
    w.until(lambda: w.motor.aligned, 1500)
    if crystal:
        w.until(lambda: w.computer.ready_at is not None, 1500)
        w.computer.outgoing.append(ENTER_BOOT_PACKET)  # rewrites a whole flash page
        assert w.until(lambda: w.main.state == "loader", 1500)
    else:
        assert w.motor.aligned
    assert "watchdog" not in [cause for chip in (w.main, w.panel) for _, cause in chip.resets]


def test_report_says_what_it_rests_on(lab, tmp_path):
    result = scenarios.SCENARIOS["start"](lab)
    data = verdict.report([result], seed=0, images={"main": lab.main}, settings={})
    verdict.save(tmp_path / "r.json", data)
    saved = json.loads((tmp_path / "r.json").read_text())
    assert len(saved["images"]["main"]) == 64 and saved["never modelled"] and "simulation only" in saved["what"]
    assert {"A-02", "A-04", "A-20"} <= set(saved["results"][0]["assumes"])
    known = (Path(__file__).parents[1] / "docs" / "assumptions.md").read_text(encoding="utf-8")
    assert all(f"| {row} |" in known for row in saved["results"][0]["assumes"])


# -- interrupts, with a program from the compiler, the way stock's was made ------------------------


@pytest.fixture(scope="module")
def interrupts(tmp_path_factory):
    """What tests/programs/interrupts.c saw. Expected values come from its settings, not from a run."""
    gcc = find_tool("arm-none-eabi-gcc")
    if not gcc:
        pytest.skip("arm-none-eabi-gcc not installed")
    # The MSYS2 build finds its libraries through PATH, as in openfw/build.py.
    env = {**os.environ, "PATH": str(Path(gcc).parent) + os.pathsep + os.environ.get("PATH", "")}
    out = tmp_path_factory.mktemp("interrupts") / "test.elf"
    source = Path(__file__).parent / "programs" / "interrupts.c"
    made = subprocess.run([gcc, "-mcpu=cortex-m3", "-mthumb", "-Os", "-nostdlib", "-ffreestanding", "-Wl,--build-id=none",
                    f"-Wl,--section-start=.vectors={APP:#x}", f"-Wl,-Ttext={APP + 0x200:#x}",
                    "-Wl,--section-start=.seen=0x20000000", "-Wl,-Tbss=0x20000100", "-Wl,-e,0",
                    "-o", out, source], capture_output=True, text=True, env=env)
    assert made.returncode == 0, made.stderr
    image = out.with_suffix(".bin")
    subprocess.run([find_tool("arm-none-eabi-objcopy"), "-O", "binary", "-j", ".vectors", "-j", ".text", "-j", ".rodata",
                    out, image], check=True, env=env)
    world = World()
    c = Chip(world, "test", image.read_bytes(), dirty=False)
    got = bytearray()
    port = Port(world, 115200, got.extend)
    join(next(u for u in c.usarts.values() if u.name == "USART2"), port)
    c.power()
    world.at(4 * MS, lambda: port.send(b"hello"))
    world.at(7 * MS, lambda: port.send(b"abcd"))
    world.run(20 * MS)
    names = "done ticks timer nested masked o0 o1 o2 o3 orders sent half whole idle left kept psp svc".split()
    seen = {n: int.from_bytes(c.ram[4 * i:4 * i + 4], "little") for i, n in enumerate(names)}
    return c, seen, got


def test_interrupts_wait_while_masked_and_come_by_priority(interrupts):
    _, seen, _ = interrupts
    assert seen["done"] == 1 and seen["masked"] == 0
    assert (seen["orders"], seen["o0"], seen["o1"]) == (2, 2, 1)


def test_registers_flags_and_both_stacks_survive_an_interrupt(interrupts):
    _, seen, _ = interrupts
    assert seen["svc"] == 1 and seen["kept"] == 0x12345678 and seen["psp"] == 0


def test_timers_interrupt_on_time_and_break_into_slower_work(interrupts):
    c, seen, _ = interrupts
    assert seen["ticks"] == 10
    assert abs(seen["timer"] - 100) <= 1      # every 100 us for 10 ms
    assert seen["nested"] >= 10               # the long tick lasts over 1 ms
    assert c.t >= 20 * MS and c.cpu.asleep


def test_serial_interrupts_send_receive_and_notice_silence(interrupts):
    _, seen, got = interrupts
    assert bytes(got) == b"abcde"
    assert seen["idle"] == 2 and (seen["half"], seen["whole"]) == (1, 1)
    assert seen["left"] == 8 - (9 - 8)        # nine bytes into eight places


# -- update mode. The loader is a stand-in, so these hold for each guess about it or say which ---------


def test_a_full_update_over_usb_ends_in_a_working_wheel(lab):
    result = scenarios.full_update(lab)
    assert result.status == verdict.PASS, result.problems
    assert {"A-20", "A-22", "A-24"} <= set(result.assumes)


def test_a_power_cut_during_an_update_depends_on_the_missing_loader_code(lab):
    result = scenarios.interrupted(lab)
    assert result.status == verdict.INCONCLUSIVE
    for guess, ends in result.measured.items():
        if "note kept" in guess:
            assert ends == "4 update mode"
        else:  # only the cut before our self-check has arrived is left to the buttons
            assert ends.startswith("1 hold View" if "View works" in guess else "1 open the wheel")
    assert scenarios.interrupted(lab, back_to_stock=True).status == verdict.BLOCKED


@pytest.mark.parametrize("answers", [True, False])
def test_the_force_is_gone_before_update_mode(lab, answers):
    """Stock's motor program keeps its force on the update message, until its power goes (EV-235)."""
    w = lab.wheel()
    w.ready()
    scenarios.set_strength(w, 100)
    w.send(w.constant(w.start_constant(0), 8000))
    w.run(50)
    assert w.motor.request > 0.5
    w.motor_wires[1].cut = not answers
    at = w.world.now
    w.send(ENTER_BOOT_PACKET)
    assert w.until(lambda: abs(w.motor.request) < 0.01, 100)
    assert w.main.state == "app" and w.world.now - at < 25 * MS
    assert w.until(lambda: w.main.state == "loader", 400)
    assert w.world.now - at < 250 * MS


@pytest.mark.parametrize("kind", clone.KINDS)
def test_our_programs_start_from_the_fast_clock_stock_uses(lab, kind):
    """The real loader may leave the chip at 216 MHz, as stock's own programs run it (EV-223)."""
    w = lab.wheel(clone=kind, dirty=0x1029040A)
    w.power()
    began = []
    for chip in (w.main, w.panel):
        began.append(chip.hz)
    assert began == [216_000_000] * 2
    assert w.ready() and w.main.hz == w.panel.hz == 72_000_000
    assert not w.computer.errors and not w.main.lost_ticks and not w.world.misuse


def test_the_dash_lights_show_how_hard_the_game_pushes(lab):
    w = lab.wheel()
    w.ready()
    w.run(500)

    def lit():
        return bytes(w.screen.values.get(0x1035 + i, 0) for i in range(10))
    off, green, blue, red = 25, 27, 28, 26
    assert lit() == bytes([off] * 10)
    slot = w.start_constant(5000)
    w.run(60)
    assert lit() == bytes([green] * 5 + [off] * 5)
    w.send(w.constant(slot, -10000))
    w.run(60)
    assert lit() == bytes([green] * 6 + [blue] * 3 + [red])
    w.send(w.constant(slot, 9800))          # not at its limit any more
    w.run(150)
    assert lit() == bytes([green] * 6 + [blue] * 3 + [off])
    w.send(bytes([13, 128]))                # the game's overall gain counts
    w.run(400)
    assert lit() == bytes([green] * 5 + [off] * 5)
    w.send(bytes([10, slot, 3, 0]))
    w.run(700)
    assert lit() == bytes([off] * 10)


@pytest.mark.parametrize("held, state", [({"VIEW"}, "loader"), ({"MENU"}, "app"), (set(), "app")])
def test_view_opens_update_mode_and_a_full_power_off_leaves_it(lab, held, state):
    """As on the owner's wheel, with a working main program (EV-324)."""
    w = lab.wheel()
    w.held |= held
    w.power().run(1000)
    assert w.main.state == state
    w.held.clear()
    w.run(1000)                     # letting go changes nothing
    assert w.main.state == state
    w.power(False).run(50)
    assert scenarios.starts(w) == "runs" and not w.main.flash[0x39000] == 1


def test_a_damaged_program_asks_for_the_loader_with_the_loaders_tick_still_on(lab):
    """The tick used to restart the program in the middle of asking, for ever (EV-206)."""
    w = lab.wheel()
    assert w.main.dirty
    w.main.flash[0x12000] ^= 1
    w.power().run(200)
    assert w.main.state == "loader" and w.main.flash[NOTE] == 1
    assert [cause for _, cause in w.main.resets] == ["power", "software"]
    assert not w.world.misuse


def test_asking_for_the_loader_survives_a_failed_flash_write(lab, monkeypatch):
    w = lab.wheel()
    w.main.flash[0x12000] ^= 1
    write, tries = w.main.program, []

    def unreliable(addr, size, value):
        tries.append(addr)
        if len(tries) > 1:
            write(addr, size, value)
    monkeypatch.setattr(w.main, "program", unreliable)
    w.power().run(400)
    assert w.main.state == "loader" and w.main.flash[NOTE] == 1 and tries.count(0x08039000) == 2


def test_each_way_an_update_can_go_wrong_has_the_rescue_the_docs_name(lab):
    """A few rows of the table in docs/protocol/firmware-update.md. The whole of it takes minutes: run `vwheel.faults`."""
    known = {f.name: f for f in faults.faults(lab.panel)}
    page = (Path(__file__).parents[1] / "docs" / "protocol" / "firmware-update.md").read_text(encoding="utf-8")
    assert all(f"| {name} |" in page for name in known)
    for name in ("power cut after the first block", "one of the first blocks lost, nobody notices", "one bit wrong in the file"):
        row = next(line for line in page.splitlines() if line.startswith(f"| {name} |")).split(" | ")
        kept, used = (faults.try_out(lab, known[name], Loader(keeps_note=k)) for k in (True, False))
        assert (kept, used) == ((row[1], True), (row[3], True)), name


def test_a_program_that_hangs_shows_no_way_back_without_buttons(lab):
    hangs = next(f for f in faults.faults(lab.panel) if "hangs" in f.name)
    assert faults.try_out(lab, hangs, Loader(buttons=False)) == (faults.OPEN, None)


def test_coverage_counts_what_ran(tmp_path):
    f = coverage.Function("f", {2, 4, 6}, {4})
    assert coverage.summary(coverage.measure([f], {(2, 4), (4, 6)})) == {
        "instructions percent": 66.7, "branches both ways percent": 0.0, "functions": 1, "never ran": []}
    assert coverage.summary(coverage.measure([f], {(2, 4), (4, 6), (4, 2), (6, 2)}))["branches both ways percent"] == 100.0


def test_the_loader_stand_in_shows_damage(lab):
    """A lost or doubled block must not look like a good update."""
    new = scenarios.package(lab.panel, lab.main)
    packets = safe_plan(new, new, (MAIN,))
    size = len(lab.main)

    def install(guess=Loader(), **how):
        w = lab.wheel(loader=guess)
        w.main.flash[NOTE] = 1
        w.power().run(700)
        update = Updater(w, how.pop("packets", packets), enter=False, **how)
        w.until(lambda: update.result, 20_000)
        return w, update

    w, update = install(lose=9)
    assert update.result == "finished" and w.main.flash[0x10000:0x10000 + size] != lab.main
    w, update = install(lose=9, wait_for_answers=True)
    assert update.result == "no answer to packet 9" and w.main.state == "loader"
    w, update = install(Loader(replies=False), wait_for_answers=True)
    assert update.result == "no answer to packet 0"
    w, _ = install(packets=[*packets[:5], bytes(packets[4][:5]) + bytes(59), *packets[5:]])
    assert any("without erasing" in what for what in w.world.misuse)


# -- drives -------------------------------------------------------------------------------------


def test_delay_and_limits_are_measured_right():
    sent = [100 * math.sin(i / 7) for i in range(300)]
    assert drives.delay(sent, [0.0] * 4 + [0.5 * v for v in sent[:-4]]) == 4
    assert drives.delay(sent, [0.0] * 300) is None and drives.delay([0.0] * 300, sent) is None
    rows = [(i * 0.002, 100 if i < 30 else 0, 50, 2.0, 3.0, (-1) ** (i // 10), 24.0 - (i == 5), 25 + i, 7, 0, 0, 0) for i in range(100)]
    found = drives.measure(rows)
    assert found["torque RMS, Nm"] == 2 and found["current RMS, A"] == 3 and found["lowest supply, V"] == 23
    assert found["game at its limit, percent of the time"] == 30 and found["warmer by, degrees"] == 99


def test_a_crash_and_a_frozen_game(lab):
    crash = drives.drive(lab, drives.DRIVES["crash"])
    assert not crash.notes and crash.measured["most asked, percent of full"] == pytest.approx(1.065 * drives.STRENGTH, abs=1)   # the smoothing goes a tenth of the change too far
    # Most of it is there within the 2 ms between two looks (EV-353), so it can read 0.
    assert 0 <= crash.measured["force arrives after, ms"] <= 4 and not crash.measured["missed milliseconds"]
    frozen = drives.drive(lab, drives.DRIVES["game-stops"])
    assert frozen.rows[-1][2] == pytest.approx(0.8 * 0.891 * drives.STRENGTH, abs=0.5)  # nothing says the game is gone
    html = drives.page([("a", lab, [crash, frozen])], 0)
    assert "/*DATA*/" not in html and '"name":"game-stops"' in html


def test_a_recording_becomes_a_drive(tmp_path):
    path = tmp_path / "force.jsonl"
    frames = ["F|1.0|10.0|1|30|0|0|0|1.000,5.0,0.1;1.010,-10.0,0.2", "F|1.1|10.0|1|30|0|0|0|1.020,30.0,0.3"]
    path.write_text("".join(json.dumps({"t": 0, "kind": "force", "frame": f}) + "\n" for f in frames) + '{"kind": "end"}\n')
    what = drives.recording(path)
    assert [what.force(t, 0, 0) for t in (0, 0.005, 0.0101, 0.5)] == [0.5, 0.5, -1.0, 1.0]
    assert what.seconds == pytest.approx(0.02) and what.aim(0) == pytest.approx(-0.1 * math.radians(450))


# -- the install tool, finding everything out over USB -------------------------------------------


def test_install_and_return_over_usb_with_a_power_cut(lab, tmp_path):
    w, link, tool = install.play(lab, tmp_path, cut=True, say=lambda text: None)
    assert link.look().program == "stock" and not tool.path.exists()
    assert w.main.flash[0x10000:].startswith(tool.stock.part(MAIN)) and tool.backup.exists()
    assert not w.loader.refused and not w.world.misuse


def test_the_command_for_a_real_wheel_on_the_virtual_one(lab, tmp_path, monkeypatch):
    """Installing ours, with the Windows part replaced by the simulated cable and one answer lost. All three steps, with the
    owner's file: `python -m openvelocity.vwheel.install ... --real-tool` (EV-331)."""
    monkeypatch.setattr(real_link, "ANSWER_WAIT", 4.0)  # the simulated erase takes 2.5 s
    monkeypatch.setattr(real_link, "PACE", 0.0)         # minutes of simulated waiting; tests/test_real_link.py checks the pace
    _, stock = install.before(lab)
    monkeypatch.setattr(installer, "APPROVED", {"stock": installer.fingerprint(stock.data), "ours": installer.fingerprint(lab.main)})
    w, buses = install.rehearse(lab, tmp_path, "answer lost", say=lambda text: None, steps=("ours",))
    assert install.VirtualLink(w).look().program == "OpenVelocity" and not (tmp_path / "update.json").exists()
    assert w.main.flash[0x10000:].startswith(lab.main) and not w.loader.refused and not w.world.misuse
    for bus in buses:
        sent = [unfilled(r) for r in bus.out]
        assert sent.count(FINISH_PACKET) == 1 and sent.count(boot_packet_erase(MAIN)) == 2   # started over once
        assert all(p[1] in (MAIN, MAIN + 1, 0x83) for p in sent[1:])


def test_a_wheel_that_never_answers_can_still_get_stock_from_the_tuner(lab, tmp_path):
    w, link, tool = install.play(lab, tmp_path, say=lambda text: None, guess=Loader(replies=False))
    assert tool.said[-1].endswith(NO_ANSWERS) and link.look().state == "update mode" and tool.path.exists()
    update = Updater(w, safe_plan(tool.stock, tool.stock, (MAIN,)), enter=False)   # the Tuner sends on without answers
    w.until(lambda: update.result, 60_000)
    w.run(500)                                       # time for the loader to clear its note
    assert update.result == "finished" and scenarios.starts(w) == "runs" and link.look().program == "stock"


def test_another_stock_version_is_left_alone(lab, tmp_path):
    start = install.pretend_stock(lab, 0x0160)
    w = replace(lab, main=start.part(MAIN)).wheel()
    w.ready()
    link = install.VirtualLink(w)
    assert link.look().version == "1.60"
    with pytest.raises(InstallError, match="runs stock 1.60"):
        Installer(link, start, lab.main, tmp_path / "update.json").install()
    assert not link.sent and w.main.state == "app" and not (tmp_path / "update.json").exists()


def test_a_delay_lasts_as_long_when_the_counted_flag_is_written_back():
    """Stock writes the counter's control word back with the flag in it, which a real chip ignores (EV-230)."""
    c = chip()
    c.store(0xE000E014, 4, 8_999)                    # every 9000 eighths of the clock
    for _ in range(2):
        c.store(0xE000E018, 4, 0)
        c.store(0xE000E010, 4, 0x10001)
        start = c.t
        while not c.load(0xE000E010, 4) >> 16:
            c.world.run(10 * US)
        assert c.t - start == pytest.approx(9_000 * 8 * SECOND / c.hz, rel=0.02)
        c.store(0xE000E010, 4, 0x10000)


def test_the_lock_bit_of_the_flash_reads_as_it_stands():
    """Stock reads the register, sets a bit and writes it back. A lock bit that stays 1 locks it again (EV-230)."""
    c = chip()
    control, key = 0x40022010, 0x40022004
    assert c.load(control, 4) & 0x80
    c.store(key, 4, 0x45670123)
    assert c.load(control, 4) & 0x80
    c.store(key, 4, 0xCDEF89AB)
    assert not c.load(control, 4) & 0x80
    c.store(control, 4, c.load(control, 4) | 1)
    c.store(0x08030000, 2, 0x1234)
    assert c.flash[0x30000:0x30002] == b"\x34\x12"
    c.store(control, 4, c.load(control, 4) | 0x80)
    assert c.load(control, 4) & 0x80 and not c.unlocked


@pytest.mark.parametrize("fault, share, guess, end", [
    ("power cut", 0.0, Loader(keeps_note=False), "works, after: off and on, hold View, off and on"),
    ("app stops", 0.5, Loader(), "works, after: run again, off and on"),
    ("message damaged", 0.5, Loader(), "works, after: off and on, off and on"),
])
def test_the_tool_s_advice_is_enough_after_a_fault(lab, fault, share, guess, end):
    assert install.rescue(lab, guess, fault, share) == end
