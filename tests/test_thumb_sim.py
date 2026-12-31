"""The Thumb interpreter, on hand-assembled code."""
import pytest

from openvelocity.thumb_sim import SimError, ThumbSim, Unsupported, asm

BASE = 0x08010000


def run(code: bytes, *args: int) -> int:
    return ThumbSim(code, BASE).call(BASE, *args)


def test_loop_with_flags_and_branches():
    # r1 = 0; do { r1 += r0; r0 -= 1 } while (r0 != 0); return r1
    assert run(asm(0x2100, 0x1809, 0x3801, 0xD1FC, 0x4608, 0x4770), 5) == 15


def test_call_push_pop_and_stub():
    code = asm(0xB510, 0xF000, 0xF802, 0x3001, 0xBD10, 0xBF00)  # push; bl +4; adds r0,#1; pop
    sim = ThumbSim(code, BASE)
    sim.stubs[BASE + 0xA] = lambda s: s.r[0] * 2
    assert sim.call(BASE, 20) == 41
    assert sim.r[13] == 0x2000F700


@pytest.mark.parametrize("value,expected", [(0x80, 0xFFFFFF80), (0x7F, 0x7F)])
def test_sign_extension(value, expected):
    assert run(asm(0xB240, 0x4770), value) == expected  # sxtb r0, r0


def test_byte_swaps():
    assert run(asm(0xBA00, 0x4770), 0x11223344) == 0x44332211  # rev
    assert run(asm(0xBA40, 0x4770), 0x11223344) == 0x22114433  # rev16
    assert run(asm(0xBAC0, 0x4770), 0x112233F4) == 0xFFFFF433  # revsh


@pytest.mark.parametrize("value,zeros", [(0, 32), (1, 31), (0x80000000, 0)])
def test_count_leading_zeros(value, zeros):
    assert run(asm(0xFAB0, 0xF080, 0x4770), value) == zeros  # clz r0, r0


def test_long_multiply():
    # high half in r0, low half in r1
    assert run(asm(0xFBA0, 0x1001, 0x4770), 0xFFFFFFFF, 2) == 1  # umull r1, r0, r0, r1
    assert run(asm(0xFB80, 0x1001, 0x4770), 0xFFFFFFFF, 2) == 0xFFFFFFFF  # smull r1, r0, r0, r1
    assert run(asm(0xFA91, 0xF081, 0x4770), 0, 0x11223344) == 0x44332211  # rev.w r0, r1
    assert run(asm(0xFA91, 0xF091, 0x4770), 0, 0x11223344) == 0x22114433  # rev16.w r0, r1
    assert run(asm(0xFBA0, 0x0101, 0x4770), 0xFFFFFFFF, 2) == 0xFFFFFFFE  # umull r0, r1, r0, r1


def test_bitfields_and_divide():
    assert run(asm(0xF3C0, 0x1080, 0x4770), 0b1010000) == 0b101 & 1  # ubfx r0, r0, #6, #1
    assert run(asm(0xF361, 0x00C7, 0x4770), 0xFF, 0) == 0b111  # bfi r0, r1, #3, #5
    assert run(asm(0xFBB0, 0xF0F1, 0x4770), 100, 7) == 14  # udiv r0, r0, r1
    for value, want in ((-5, 0), (2, 2), (9, 3)):
        assert run(asm(0xF380, 0x0002, 0x4770), value & 0xFFFFFFFF) == want  # usat r0, #2, r0
    assert run(asm(0xF300, 0x0002, 0x4770), 0xFFFFFFF0) == 0xFFFFFFFC  # ssat r0, #3, r0


def test_it_block_leaves_flags_alone():
    # cmp r0, #0; ite eq; moveq r0, #1; movne r0, #2; bx lr
    code = asm(0x2800, 0xBF0C, 0x2001, 0x2002, 0x4770)
    assert run(code, 0) == 1 and run(code, 9) == 2


def test_load_and_store_multiple():
    # stmia r0!, {r1, r2}; subs r0, #8; ldmia r0!, {r3, r4}; subs r0, r4, r3; bx lr
    assert run(asm(0xC006, 0x3808, 0xC818, 0x1AE0, 0x4770), 0x20000000, 3, 10) == 7


def test_bad_programs_fail_loudly():
    with pytest.raises(SimError, match="write outside"):
        run(asm(0x6008, 0x4770), 1, 0x08000000)  # str r0, [r1] into flash
    with pytest.raises(SimError, match="unaligned"):
        run(asm(0x6808, 0x4770), 0, 0x20000001)
    with pytest.raises(SimError, match="no end"):
        run(asm(0xE7FE))
    with pytest.raises(Unsupported):
        run(asm(0xDF00))  # svc
