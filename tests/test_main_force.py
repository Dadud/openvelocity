"""Force feedback in our main firmware: a simulated game, and a model of the motor chip."""
from dataclasses import replace
from pathlib import Path
import random

import pytest

from openvelocity.config import resolve_archive
from openvelocity.settings import Profile, Settings
from openvelocity.thumb_sim import ThumbSim
from test_main_firmware import (BASE, MOTOR_RX, Board, board, image, motor_status, parse_reports,  # noqa: F401
                                ready, stock_main, with_sum)

ACK = b"\x1e\x03\0"


def u16(value):
    return (value & 0xFFFF).to_bytes(2, "little")


def set_effect(slot, kind=1, duration=1000, gain=255, direction=64):
    return bytes([1, slot, kind]) + u16(duration) + bytes(4) + bytes([gain, 1, 4, direction, 0]) + bytes(4)


def constant(slot, level):
    return bytes([5, slot]) + u16(level)


def operation(slot, what=1, repeats=1):
    return bytes([10, slot, what, repeats])


class Motor:
    """What the stock motor chip does with force messages, as docs/firmware/part4-main.md has it."""

    def __init__(self):
        self.counter = 0
        self.applied = []
        self.enabled = self.paused = False
        self.gain = 0
        self.slots = [bytearray(60) for _ in range(15)]

    def take(self, frame):
        assert len(frame) == 24 and frame[:2] == b"\x1e\x03"
        if frame[2] != self.counter:
            self.counter = frame[2]
            self.apply(frame[3:])

    def apply(self, r):
        self.applied.append(bytes(r))
        kind, slot = r[0], self.slots[r[1]] if r[1] < 15 else None
        moves = {1: {0x30: 3, 0x31: 4, 13: 12, 14: 13, 1: 2, 4: 9, 12: 11}, 5: {10: 2, 11: 3},
                 2: {6: 2, 7: 3, 8: 4, 9: 5, 0x34: 6, 0x35: 7, 0x32: 8, 0x33: 9},
                 4: {10: 2, 11: 3, 2: 4, 3: 5, 0x28: 6, 0x29: 7, 0x2E: 8, 0x2F: 9},
                 6: {0x2A: 2, 0x2B: 3, 0x2C: 4, 0x2D: 5},
                 3: {16 + 12 * r[2] + i: 3 + i for i in range(12)}}
        if kind in moves:
            assert 1 <= r[1] <= 13
            for to, at in moves[kind].items():
                slot[to] = r[at]
        elif kind == 10:
            assert 1 <= r[1] <= 13 and r[2] in (1, 2, 3)
            if r[2] == 1 and r[3]:
                total = r[3] * int.from_bytes(slot[0x30:0x32], "little")
                slot[0x30:0x32] = u16(0x7FFF if r[3] == 255 else total)
            if r[2] == 2:
                for other in self.slots:
                    other[0] &= 0xFD
            slot[0] = slot[0] & 0xFD if r[2] == 3 else 2
        elif kind == 11:
            assert r[1] == 0xFF
            self.slots = [bytearray(60) for _ in range(15)]
        elif kind == 12:
            if r[1] == 4:
                self.slots = [bytearray(60) for _ in range(15)]
            elif r[1] == 3:
                for slot in self.slots:
                    slot[0] &= 0xFD
            elif r[1] in (1, 2):
                self.enabled = r[1] == 1
            elif r[1] in (5, 6):
                self.paused = r[1] == 5
        elif kind == 13:
            self.gain = r[1]
        else:
            raise AssertionError(r.hex())

    def playing(self):
        return {i for i, s in enumerate(self.slots) if s[0] == 2}

    def duration(self, slot):
        return int.from_bytes(self.slots[slot][0x30:0x32], "little")

    def level(self, slot):
        return int.from_bytes(self.slots[slot][10:12], "little", signed=True)


class Rig:
    """The wheel, a game and a motor chip that answers."""

    def __init__(self, b: Board, motor=None, position=0):
        self.b, self.motor, self.position = b, motor or Motor(), position
        self.hears = self.answers = True
        self.settings = []
        self.times = []

    def run(self, ms=40):
        for i in range(ms):
            if i % 5 == 0:
                self.b.serial(MOTOR_RX, motor_status(self.position))
            self.b.run(1)
            for at, frame in self.b.sent:
                self.times.append(at)
                if frame[0] == 0x1E and self.hears:
                    self.motor.take(frame)
                    if self.answers:
                        self.b.serial(MOTOR_RX, ACK)
                elif frame[:2] == b"\x45\x01":
                    self.settings.append(frame)
            self.b.sent.clear()
        return self

    def send(self, *reports):
        for report in reports:
            self.b.offer(1, report)
        return self

    def create(self, kind=1):
        """The slot the wheel chose, or 0, and its status."""
        assert self.b.request(0x21, 9, 0x0305, 0, 4, bytes([5, kind, 0, 0])) == b""
        answer = self.b.request(0xA1, 1, 0x0306, 0, 5)
        assert len(answer) == 5 and answer[0] == 6
        self.room = int.from_bytes(answer[3:], "little")
        assert (answer[1] != 0) == (answer[2] == 1)
        return answer[1], answer[2]


@pytest.fixture
def rig(ready):  # noqa: F811
    r = Rig(ready).run(80)
    r.motor.applied.clear()
    return r


def test_descriptor_matches_what_the_motor_chip_reads(ready):  # noqa: F811
    sizes, _ = parse_reports(ready.request(0x81, 6, 0x2200, 0, 4096))
    want = {1: 17, 2: 9, 3: 14, 4: 9, 5: 3, 6: 5, 10: 3, 11: 1, 12: 1, 13: 1}
    assert {n: bits for (kind, n), bits in sizes.items() if kind == "out" and n != 0x67} == \
        {n: 8 * size for n, size in want.items()}
    assert {n: bits for (kind, n), bits in sizes.items() if kind == "feature"} == {5: 24, 6: 32, 7: 32, 0x4F: 112 * 8, 0x50: 32 * 8}
    assert sizes["in", 2] == 16
    assert ready.request(0xA1, 1, 0x0307, 0, 5) == b"\x07" + u16(13 * 60) + b"\x0d\x03"
    assert ready.request(0xA1, 1, 0x0102, 0, 3) == b"\x02\x1e\0"


def fields(descriptor):
    """Every field as (kind, report, first bit, size, count, flags, usages, collections, globals)."""
    state, local, stack, at, i, out = {}, [], [], {}, 0, []
    while i < len(descriptor):
        head = descriptor[i]
        size = (0, 1, 2, 4)[head & 3]
        raw = descriptor[i + 1:i + 1 + size]
        assert len(raw) == size and head != 0xFE
        value, i, tag = int.from_bytes(raw, "little"), i + 1 + size, head & 0xFC
        if tag in (0x08, 0x18, 0x28):
            local.append(value if size == 4 else state[0x04] << 16 | value)
        elif tag == 0xA0:
            stack.append(local[0])
            local = []
        elif tag == 0xC0:
            stack.pop()
            assert not local
        elif tag in (0x80, 0x90, 0xB0):
            key = {0x80: "in", 0x90: "out", 0xB0: "feature"}[tag], state[0x84]
            start = at.get(key, 0)
            at[key] = start + state[0x74] * state[0x94]
            out.append((*key, start, state[0x74], state[0x94], value, local, tuple(stack), dict(state)))
            local = []
        else:
            assert tag in (0x04, 0x14, 0x24, 0x34, 0x44, 0x54, 0x64, 0x74, 0x84, 0x94), hex(head)
            state[tag] = int.from_bytes(raw, "little", signed=tag in (0x14, 0x24, 0x34, 0x44))
    assert not stack and all(bits % 8 == 0 for bits in at.values())
    return out


def test_descriptor_is_one_that_drivers_accept(ready):  # noqa: F811
    """What Linux hid-pidff checks, and what Wine's driver learned by testing Windows."""
    found, reports = {}, {}
    for kind, report, start, size, count, flags, usages, inside, g in fields(ready.request(0x81, 6, 0x2200, 0, 4096)):
        if flags & 1:
            assert not usages
            continue
        assert g[0x14] < g[0x24] and g.get(0x34, 0) <= g.get(0x44, 0) and size <= 32
        assert g[0x24] < 1 << size and (g[0x14] >= 0 or -g[0x14] <= 1 << size - 1)
        assert start // 8 == (start + size - 1) // 8 or start % 8 == 0
        if inside[-1] >> 16 != 0x0F:
            continue
        assert len(set(usages)) == len(usages)
        # A list of choices, or one name per value: Linux skips anything else.
        assert len(usages) == (count if flags & 2 else g[0x24] - g[0x14] + 1) or usages == [0xF00AC]
        assert reports.setdefault((kind, report), inside[1]) == inside[1]  # one report, one purpose
        for usage in usages:
            found[inside[1] & 0xFF, inside[-1] & 0xFF, usage & 0xFFFF] = kind, g
    purposes = {(kind, purpose & 0xFF) for (kind, _), purpose in reports.items()}
    assert purposes == {("in", 0x92), ("feature", 0xAB), ("feature", 0x89), ("feature", 0x7F)} | \
        {("out", p) for p in (0x21, 0x5A, 0x5F, 0x6E, 0x73, 0x74, 0x77, 0x90, 0x96, 0x7D)}
    for (purpose, where, usage), (_, g) in found.items():
        if usage == 0x22:
            assert (g[0x14], g[0x24]) == (1, 13), purpose  # Linux takes the number of effects from this
        if usage in (0x50, 0x51, 0x54, 0x5C, 0x5E, 0x72):
            assert (g[0x64], g[0x54]) == (0x1003, 0xFD)  # milliseconds
        elif usage == 0x71:
            assert (g[0x64], g[0x54]) == (0x14, 0xFE)  # hundredths of a degree
        elif purpose == 0x21 and where == 0x57:
            assert (g[0x64], g[0x54]) == (0, 0xFE)  # a direction has no unit in stock, which Windows is known to handle (EV-388)
        else:
            assert not g.get(0x64) and not g.get(0x54)
    for where, usages in ((0x25, (0x26, 0x27, *range(0x30, 0x35), *range(0x40, 0x44))), (0x78, range(0x79, 0x7C)),
                          (0x96, range(0x97, 0x9D)), (0x8B, range(0x8C, 0x8F))):
        assert {u for _, w, u in found if w == where} == set(usages)


def test_starts_clean(ready):  # noqa: F811
    motor = Motor()
    motor.counter = 1  # the first message is ignored, because its counter happens to match
    motor.slots[3][0] = 2
    motor.paused = True
    rig = Rig(ready, motor).run(80)
    assert motor.playing() == set() and motor.enabled and not motor.paused and motor.gain == 255


def test_a_game_plays_an_effect(rig):
    slot, status = rig.create(1)
    assert (slot, status, rig.room) == (1, 1, 12 * 60)
    rig.send(set_effect(slot, gain=200), constant(slot, -5000), operation(slot)).run()
    assert rig.motor.playing() == {1} and rig.motor.level(1) == -3921 and rig.motor.slots[1][4] == 255   # 5000 * 200 / 255
    rig.send(constant(slot, 700)).run(12)
    assert rig.motor.level(1) == 549
    rig.send(operation(slot, 3)).run(12)
    assert rig.motor.playing() == set()


def test_thirteen_effects_and_no_more(rig):
    assert [rig.create(k)[0] for k in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 1, 1)] == list(range(1, 14))
    assert rig.create() == (0, 2) and rig.room == 0
    rig.send(b"\x0b\x05")
    assert rig.create(3) == (5, 1)
    assert rig.create(0) == (0, 3) and rig.create(12) == (0, 3)


def test_a_stopped_effect_keeps_its_slot(rig):
    """Stock hands the slot of a stopped effect to a new one."""
    a, b = rig.create()[0], rig.create()[0]
    rig.send(set_effect(b), constant(b, 1234), operation(b), operation(b, 3), bytes([11, a])).run()
    assert rig.create()[0] == a and rig.create()[0] not in (a, b)
    rig.send(operation(b)).run()
    assert rig.motor.playing() == {b} and rig.motor.level(b) == 1234


def test_a_reused_slot_has_nothing_left_in_it(rig):
    keep, slot = rig.create()[0], rig.create()[0]
    reports = [b"\x02" + bytes([slot]) + b"\x11" * 8, b"\x03" + bytes([slot, 0]) + b"\x22" * 12,
               b"\x03" + bytes([slot, 1]) + b"\x33" * 12, b"\x04" + bytes([slot]) + b"\x44" * 8,
               constant(slot, 9), b"\x06" + bytes([slot]) + b"\x55" * 4]
    rig.send(set_effect(slot), *reports, operation(slot)).run(60)
    assert all(rig.motor.slots[slot][at] for at in (6, 0x10, 0x1C, 0x28, 0x2A, 0x34))
    rig.send(bytes([11, slot]))
    assert rig.create(3)[0] == slot
    rig.send(set_effect(slot, 3)).run(60)
    want = bytearray(60)
    want[1], want[4], want[12], want[13], want[0x30:0x32] = 3, 255, 4, 64, u16(1000)
    assert rig.motor.slots[slot] == want and rig.motor.playing() == set() and keep != slot
    rig.send(constant(slot, 77), bytes([11, slot]))  # constant and periodic share a field
    assert rig.create(3)[0] == slot and rig.run().motor.level(slot) == 0
    rig.send(bytes([11, slot]), bytes([11, keep])).run()
    assert rig.motor.applied[-1][:2] == b"\x0b\xff"


def test_limits_a_driver_could_not_express(rig):
    slot = rig.create(8)[0]
    rig.send(set_effect(slot, 8), bytes([3, slot, 0]) + u16(-5) + u16(9000) + u16(-9000) + b"\xff" * 6).run()
    assert rig.motor.slots[slot][16:28] == u16(-5) + u16(9000) + u16(-9000) + u16(10_000) * 3


def test_starting_again_does_not_stretch_the_effect(rig):
    slot = rig.create()[0]
    rig.send(set_effect(slot, duration=300), operation(slot, repeats=4)).run()
    assert rig.motor.duration(slot) == 1200
    rig.send(operation(slot, repeats=4)).run()
    assert rig.motor.duration(slot) == 1200
    rig.send(operation(slot)).run()
    assert rig.motor.duration(slot) == 300
    rig.send(operation(slot, repeats=200)).run()
    assert rig.motor.duration(slot) == 0x7FFF  # would wrap around: endless instead
    for endless in (0xFFFF, 0):
        rig.send(set_effect(slot, duration=300), set_effect(slot, duration=endless), operation(slot, repeats=9)).run()
        assert rig.motor.duration(slot) == 0x7FFF
    rig.send(set_effect(slot, duration=300), operation(slot, repeats=0)).run()
    assert rig.motor.duration(slot) == 300


def test_newest_value_wins_when_a_game_is_too_fast(rig):
    a, b = rig.create()[0], rig.create()[0]
    rig.send(set_effect(a), set_effect(b), operation(a), operation(b)).run()
    before = len(rig.motor.applied)
    for level in range(200):
        rig.send(set_effect(a, duration=level + 1), constant(a, level), constant(b, -level))
        rig.run(1)
    rig.run(25)
    assert rig.motor.level(a) == 199 and rig.motor.level(b) == -199 and rig.motor.duration(a) == 200
    assert len(rig.motor.applied) - before < 460  # of 600: two a millisecond at most
    seen = [int.from_bytes(m[2:4], "little") for m in rig.motor.applied[before:] if m[:2] == bytes([5, a])]
    assert seen == sorted(seen) and len(seen) > 8


def test_order_survives_a_full_queue(rig):
    """More commands than fit at once: the computer is made to wait and nothing is lost."""
    slot = rig.create()[0]
    rig.send(set_effect(slot)).run()
    rig.motor.applied.clear()
    script = [r for level in range(20) for r in (constant(slot, level), operation(slot, 1 if level % 2 else 3))]
    for report in script:
        while rig.b.ep[1] >> 12 & 3 != 3 or rig.b.ep[1] & 0x8080:
            rig.run(1)
        at = rig.b.word(rig.b.cell(12))
        for i in range(0, len(report), 2):
            rig.b.poke(rig.b.cell(at + i), int.from_bytes(report[i:i + 2], "little"))
        rig.b.poke(rig.b.cell(14), 0x8400 | len(report))
        rig.b.ep[1] = rig.b.ep[1] & ~0x3000 | 0x2000 | 0x8000
        rig.run(1)
    rig.run(120)
    assert [m[:len(r)] for m, r in zip(rig.motor.applied, script)] == script
    assert all(m[:4] == script[-2] for m in rig.motor.applied[len(script):])  # only the last force, repeated


def test_bad_reports_never_reach_the_motor(rig):
    slot = rig.create()[0]
    rig.send(set_effect(slot)).run()
    rig.motor.applied.clear()
    bad = [set_effect(0), set_effect(2), set_effect(14), set_effect(255), set_effect(slot, 0), set_effect(slot, 12),
           set_effect(slot)[:17], constant(7, 1), constant(slot, 1)[:3], operation(0), operation(9), operation(slot, 0),
           operation(slot, 4), b"\x03" + bytes([slot, 2]) + bytes(12), b"\x0b\x03", b"\x0b\0", b"\x0c\0", b"\x0c\x07",
           b"\x07" + bytes([slot]) + bytes(14), b"\x08\x01\x01", b"\x09\0\0", b"\x0e" + bytes([slot]) + bytes(3), b"\x0c",
           b"\xff" * 64]
    rig.send(*bad).run(60)
    assert rig.motor.applied == []
    assert rig.create()[0] == 2


def test_random_reports_are_always_safe(rig):
    """The motor model asserts that everything it gets is well formed."""
    rng = random.Random(11)
    for _ in range(150):
        report = bytes([rng.randrange(16), rng.choice((0, 1, 2, 3, 13, 14, 255)), rng.randrange(5)])
        if rng.random() < 0.2:
            rig.create(rng.randrange(14))
        rig.send(report + rng.randbytes(rng.randrange(40))).run(4)
    rig.send(b"\x0c\x04").run(80)
    assert rig.motor.playing() == set() and rig.create()[0] == 1


@pytest.mark.parametrize("how", ["sleep", "reset", "game asks"])
def test_force_ends_with_the_computer(rig, how):
    slot = rig.create()[0]
    rig.send(set_effect(slot, duration=0x7FFF), constant(slot, 9000), operation(slot)).run(560)
    assert rig.motor.playing() == {slot} and rig.settings[-1][7:11] == bytes([25, 100, 25, 25])
    if how == "game asks":
        rig.send(b"\x0c\x04")
    else:
        rig.b.istr |= 0x800 if how == "sleep" else 0x400
    rig.run(60)
    assert rig.motor.playing() == set()
    assert rig.settings[-1][7:11] == (bytes([25, 100, 25, 25]) if how == "game asks" else b"\0\x64\0\0")


def strengths(rig):
    return [f[7] for f in rig.settings]


def test_force_comes_back_gradually(rig):
    rig.run(560)
    assert strengths(rig)[-1] == 25 and max(b - a for a, b in zip(strengths(rig), strengths(rig)[1:])) == 1
    rig.settings.clear()
    rig.b.istr |= 0x800  # asleep
    rig.run(60)
    rig.b.istr |= 0x1000
    rig.run(580)
    assert strengths(rig)[1] == 0 and strengths(rig)[-1] == 25
    assert max(b - a for a, b in zip(strengths(rig)[1:], strengths(rig)[2:])) == 1


def test_holding_power_leaves_the_force_alone(rig):
    """As in stock. Only switching off ends it."""
    rig.position = 99_999  # against the end stop
    rig.run(560)
    before = rig.settings[-1]
    assert torque(before) == -3166 and before[7:11] == bytes([25, 100, 25, 25])
    rig.b.held.add("POWER")
    rig.settings.clear()
    rig.run(400)
    assert set(rig.settings) == {before}


def test_lost_link_starts_over(rig):
    slot = rig.create()[0]
    rig.send(set_effect(slot), operation(slot)).run()
    rig.b.run(130)  # no status from the motor chip
    rig.b.sent.clear()
    assert rig.create() == (0, 3)
    rig.motor = Motor()
    rig.run(80)
    assert rig.motor.enabled and rig.motor.playing() == set() and rig.create()[0] == 1


def test_unanswered_messages_are_repeated_then_dropped(rig):
    slot = rig.create()[0]
    rig.hears = False
    rig.send(set_effect(slot)).run(60)
    rig.hears = True
    rig.run(20)
    assert [m[0] for m in rig.motor.applied] == [1]
    rig.hears = False
    rig.send(operation(slot)).run(260)
    rig.hears = True
    rig.run(80)
    assert rig.motor.applied[-1][:2] == b"\x0d\xff" and rig.motor.playing() == set()  # started over
    assert rig.create()[0] == 1


def test_a_late_answer_neither_repeats_nor_loses_anything(rig):
    slot = rig.create()[0]
    rig.answers = False
    rig.send(set_effect(slot, duration=100)).run(50)
    rig.answers = True
    rig.run(20)
    rig.answers = False
    rig.send(operation(slot, repeats=3)).run(50)
    rig.answers = True
    rig.run(20)
    assert rig.motor.duration(slot) == 300 and len(rig.motor.applied) == 2
    rig.answers = False
    rig.send(constant(slot, 1)).run(20)
    rig.send(constant(slot, 2)).run(20)  # must not replace the one already on its way
    rig.answers = True
    rig.run(40)
    assert rig.motor.level(slot) == 2


def test_frames_that_arrive_in_pieces(rig):
    slot = rig.create()[0]
    rig.hears = False
    rig.send(set_effect(slot)).run(8)
    for n in range(1, 30, 4):
        frame = motor_status(-700 * n) + ACK
        for piece in (frame[:n], frame[n:31], frame[31:]):
            rig.b.serial(MOTOR_RX, piece)
            rig.b.run(1)
        x = int.from_bytes(rig.b.report()[1:3], "little", signed=True)
        assert abs(x - n * 700 * 32767 / 20475) <= 1.01
    rig.b.sent.clear()
    rig.b.run(15)
    assert all(m[0] == 0x45 for _, m in rig.b.sent)  # the answer was heard


def expected(report, kind, gain, overall=255):
    """What the motor program has to be told to play what the standard says (EV-241, EV-242)."""
    def less(at, by=1):
        value = int.from_bytes(report[at:at + 2], "little", signed=True) * gain * overall / 255 / 255
        report[at:at + 2] = u16(int(int(value) / by))
    report = bytearray(report)
    if report[0] == 1:
        report[2], report[9] = {6: 7, 7: 6, 11: 9}.get(kind, kind), 255
    for at in {2: (2, 4), 3: (5, 7), 5: (2,), 6: (2, 4)}.get(report[0], ()):
        less(at)
    if report[0] == 4:
        less(2, 2 if kind == 3 else 1)
        less(4, 2)
    return bytes(report)


def sent_for(rig, slot, number):
    return [m for m in rig.motor.applied if m[0] == number and m[1] == slot]


@pytest.mark.parametrize("kind", range(1, 12))
def test_every_effect_follows_both_gains_and_the_standard(rig, kind):
    slot = rig.create(kind)[0]
    levels = {1: constant(slot, -8000), 2: bytes([6, slot]) + u16(-8000) + u16(6000)}.get(
        kind, bytes([4, slot]) + u16(8000) + u16(-2000) + u16(9000) + u16(40) if kind < 8
        else bytes([3, slot, 0]) + u16(500) + u16(8000) + u16(-7000) + u16(9000) * 2 + u16(100))
    envelope = bytes([2, slot]) + u16(1000) + u16(3000) + u16(20) + u16(30)
    begin = set_effect(slot, kind, gain=100)
    rig.send(begin, envelope, levels, operation(slot)).run()
    for report in (begin, envelope, levels):
        assert sent_for(rig, slot, report[0])[-1] == expected(report, kind, 100).ljust(21, b"\0")
    rig.motor.applied.clear()
    rig.send(bytes([13, 128])).run()             # changes what is already playing, and nothing else
    assert sent_for(rig, slot, levels[0])[0] == expected(levels, kind, 100, 128).ljust(21, b"\0")
    assert not sent_for(rig, slot, 1) and not sent_for(rig, slot, 10) and rig.motor.playing() == {slot}
    rig.send(set_effect(slot, kind, gain=255), bytes([13, 255])).run()
    assert sent_for(rig, slot, levels[0])[-1] == expected(levels, kind, 255).ljust(21, b"\0")
    rig.send(bytes([12, 4])).run()               # a reset gives the next game full gain again
    slot = rig.create(1)[0]
    rig.send(set_effect(slot), constant(slot, 3000)).run()
    assert rig.motor.level(slot) == 3000


def swing(rig, degrees, ms, times):
    """The wheel goes from side to side: this far each way from the center, this long for each way."""
    rig.settings.clear()
    for i in range(times):
        for step in range(ms):
            way = 1 if i % 2 else -1
            rig.position = round(way * (2 * step / ms - 1) * degrees * 45.5)
            rig.run(1)


@pytest.mark.parametrize("degrees, ms, guarded", [(40, 200, True), (20, 120, True), (10, 60, False), (60, 500, False)])
def test_a_swing_no_hand_makes_is_calmed(rig, degrees, ms, guarded):
    """25 percent strength and damping by default. Rough road is too narrow to count, a driver too slow."""
    rig.run(560)
    swing(rig, degrees, ms, 5)
    assert (min([25] + [f[7] for f in rig.settings]), max([25] + [f[9] for f in rig.settings])) == (25, 100 if guarded else 25)
    swing(rig, degrees, ms, 5)                     # damping alone wasn't enough
    strength, damping = [f[7] for f in rig.settings] or [25], [f[9] for f in rig.settings] or [25]
    assert (min(strength), max(damping)) == ((12, 100) if guarded else (25, 25))
    rig.run(1700)
    assert (rig.settings[-1][7], rig.settings[-1][9]) == (25, 25)


def test_messages_leave_the_motor_chip_time(rig):
    slot = rig.create()[0]
    rig.times.clear()
    for level in range(60):
        rig.send(constant(slot, level)).run(2)
    gaps = [b - a for a, b in zip(rig.times, rig.times[1:])]
    assert min(gaps) >= 0.4 and len(gaps) > 20   # stock leaves as much (EV-226)


def test_a_new_force_doesn_t_wait(rig):
    """On its way within 2 ms, whatever else is being sent (EV-233)."""
    slot = rig.create()[0]
    for level in range(1, 40):
        rig.motor.applied.clear()
        rig.send(constant(slot, level)).run(3)
        assert [m[0] for m in rig.motor.applied] == [5], level
        rig.run(level % 7)


def test_an_ack_inside_a_status_frame_does_not_count(rig):
    slot = rig.create()[0]
    rig.hears = False
    rig.position = int.from_bytes(ACK + b"\0", "little")  # these bytes, as a position
    rig.send(set_effect(slot)).run(30)
    rig.hears = True
    rig.run(20)
    assert [m[0] for m in rig.motor.applied] == [1]


# -- end stops ------------------------------------------------------------------------------


def torque(frame):
    return int.from_bytes(frame[2:4], "little", signed=True)


def test_end_stops_push_back(rig):
    def at(position):
        rig.position = position
        return torque(rig.run(45).settings[-1])

    assert [at(p) for p in (0, 20_475, 20_575, -20_575)] == [0, 0, 0, 0]
    assert [at(p) for p in (20_675, -20_675, 99_999, -2**31)] == [-190, 190, -3166, 3166]
    assert [f for f in rig.settings if f != with_sum(f[:-2])] == []
    rig.b.poke(rig.b.symbols["aligned_ms"], 19_990)  # full strength after 20 seconds
    assert [at(p) for p in (20_675, 99_999, -99_999)] == [-570, -9500, 9500]


def allow_unaligned(sim):
    """Stock was built for unaligned access. Ours isn't."""
    load, store = sim.read, sim.write
    sim.read = lambda a, n: sum(load(a + i, 1) << 8 * i for i in range(n))
    sim.write = lambda a, n, v: [store(a + i, 1, v >> 8 * i & 0xFF) for i in range(n)]


def stock_end_stop(program, position, gentle):
    sim = ThumbSim(program, BASE)
    allow_unaligned(sim)

    def put(at, value, size=4):
        for i, byte in enumerate(value.to_bytes(size, "little", signed=value < 0)):
            sim.ram[at + i] = byte

    put(0x2000A466, 0x20, 1)      # position known
    put(0x20000280, position)
    put(0x2000026C, 20_475)
    put(0x2000022C, gentle, 1)    # the gentle phase
    sim.stubs[0x08023DB6] = lambda s: 0
    sim.stubs[0x0801AD7A] = lambda s: 0
    sim.call(0x08013FD0)
    sim.call(0x0801405A, 0)
    return int.from_bytes(bytes(sim.ram.get(0x20000608 + i, 0) for i in range(2)), "little", signed=True)


def test_same_end_stop_as_stock(rig, stock_main):  # noqa: F811
    rng = random.Random(3)
    for gentle in (1, 0):
        if not gentle:
            rig.b.poke(rig.b.symbols["aligned_ms"], 20_000)
        for position in (0, 20_575, 20_576, -20_576, 22_240, 22_242, 22_260, *(rng.randrange(-24_000, 24_000) for _ in range(12))):
            rig.position = position
            ours = torque(rig.run(30).settings[-1])
            assert abs(ours - stock_end_stop(stock_main, position, gentle)) <= 1, position


# -- against the stock motor program's own message handler ----------------------------------


class StockMotor:
    def __init__(self, program):
        self.sim = sim = ThumbSim(program, 0x08006000)
        sim.stubs[0x08009308] = lambda s: 0
        allow_unaligned(sim)
        sim.ram[0x20000150] = 1

    def call(self, routine, data):
        for i, byte in enumerate(data.ljust(24, b"\0")):
            self.sim.ram[0x20005000 + i] = byte
        self.sim.call(routine, 0x20005000)

    def take(self, frame):
        for i, byte in enumerate(frame):
            self.sim.ram[0x20000D1C + i] = byte
        self.sim.ram[0x200000E8] = 1
        self.sim.call(0x0800FEEC)
        assert self.sim.ram[0x200000EE]  # it will confirm this

    def slots(self):
        """Playing or not, then the values. Idle slots are 0 or 1 in stock; only 2 plays."""
        raw = [bytes(self.sim.ram.get(0x200017D8 + 60 * i + j, 0) for j in range(60)) for i in range(15)]
        return [(s[0] == 2, s[1:]) for s in raw]


@pytest.fixture(scope="module")
def stock_motor(stock_main):  # noqa: F811
    return (Path(resolve_archive()) / "firmware" / "VelocityOneTuner_Firmware.bin").read_bytes()[0x2C000:0x39000]


def test_stock_motor_ends_up_with_the_same_effects(ready, stock_motor):  # noqa: F811
    """A random game played through our firmware, and the same reports straight into stock."""
    rng = random.Random(8)

    def condition(slot, axis):
        return bytes([3, slot, axis]) + rng.randbytes(6) + b"".join(u16(rng.randrange(10_001)) for _ in range(3))

    ours, theirs = StockMotor(stock_motor), StockMotor(stock_motor)
    rig = Rig(ready, ours).run(80)
    for _ in range(3):
        slots = [rig.create(kind)[0] for kind in rng.choices(range(1, 12), k=6)]
        for slot in slots:
            theirs.call(0x0801179C, b"\x05\x01\0\0")
            assert theirs.sim.ram[0x20000179] == slot
            kind, gain = rng.randrange(1, 12), rng.randrange(256)
            for report in (set_effect(slot, kind, rng.randrange(1, 9000), gain, rng.randrange(256)),
                           bytes([2, slot]) + rng.randbytes(8), condition(slot, 0),
                           condition(slot, 1), bytes([4, slot]) + rng.randbytes(8),
                           constant(slot, rng.randrange(-10_000, 10_000)), bytes([6, slot]) + rng.randbytes(4),
                           operation(slot, rng.choice((1, 1, 2, 3)), rng.choice((0, 1, 3, 255)))):
                rig.send(report).run(12)
                theirs.call(0x0800CD68, expected(report, kind, gain))
        rig.run(30)
        assert ours.slots() == theirs.slots() and any(playing for playing, _ in ours.slots())
        rig.send(b"\x0b\xff").run(30)
        theirs.call(0x0800CD68, b"\x0b\xff")
        assert ours.slots() == theirs.slots() == [(False, bytes(59))] * 15


def test_the_app_can_see_what_the_game_asks_for(rig):
    """For tracing a weak force (EV-388): the strongest push since the last look, and how the effect was described."""
    from openvelocity.identity import game_force

    def seen():
        return game_force(rig.b.request(0xA1, 1, 0x0350, 0, 33))
    assert seen()["level"] == 0
    slot, _ = rig.create()
    rig.send(bytes([13, 128]), set_effect(slot, gain=51, direction=64), constant(slot, 2000)).run()
    rig.send(constant(slot, -6300)).run()
    rig.send(constant(slot, 100)).run()
    assert seen() == {"kind": 1, "axes": 4, "direction": 90, "gain": 20, "overall": 50, "level": 63, "updates": 0}
    assert seen()["level"] == 0, "a look starts the next one from nothing"


def test_a_direction_is_described_as_in_stock(ready):  # noqa: F811
    """One byte for a full turn of 36000, without a unit. With degrees as its unit the force was very weak on Windows (EV-388)."""
    d = ready.request(0x81, 6, 0x2200, 0, 4096)
    at = d.index(bytes([0x0B, 1, 0, 0x0A, 0, 0x0B, 2, 0, 0x0A, 0]))
    until = d.index(bytes([0x91, 2]), at)
    assert d[at:until] == bytes([0x0B, 1, 0, 0x0A, 0, 0x0B, 2, 0, 0x0A, 0, 0x65, 0, 0x55, 0xFE, 0x15, 0, 0x26, 0xFF, 0, 0x35, 0,
                                 0x47, 0xA0, 0x8C, 0, 0, 0x75, 8, 0x95, 2])


def test_force_true_to_the_game_has_no_bend_and_never_asks_for_more(rig):
    """Stock's motor program bends each constant force at half of full (EV-392). What we send it makes a straight line with the same top."""
    def motor(level):   # the bend, measured with motor_bench on the owner's file: 1.015 and 0.338 units for each step
        return level * 1.015 if level <= 5000 else 5075 + (level - 5000) * 0.3384

    def switch(even):
        data = replace(Settings(), profiles=(replace(Profile(), even=even),) * 4).encode()
        assert rig.b.request(0x21, 9, 0x034F, 0, 113, bytes([0x4F]) + data) is not None
        rig.run(60)
    slot, _ = rig.create()
    rig.send(set_effect(slot, gain=255), constant(slot, 9000), operation(slot)).run()
    assert rig.motor.level(1) == 9000
    switch(1)
    assert rig.motor.level(1) == 8000, "a force that stays is sent again after the switch"
    for level in (0, 1, 500, 3000, 7499, 7500, 7501, 9000, 10000):
        for sign in (1, -1):
            rig.send(constant(slot, sign * level)).run(12)
            sent = rig.motor.level(1)
            assert sent * sign >= 0 and abs(sent) <= level and motor(abs(sent)) == pytest.approx(0.6767 * level, abs=3)
    switch(0)
    assert rig.motor.level(1) == -10000


def test_updates_are_counted_between_looks(rig):
    from openvelocity.identity import game_force

    def seen():
        return game_force(rig.b.request(0xA1, 1, 0x0350, 0, 33))["updates"]
    slot, _ = rig.create()
    rig.send(set_effect(slot), operation(slot)).run()
    seen()
    for i in range(41):
        rig.send(constant(slot, i)).run(4)
    assert seen() == 40 and seen() == 0
