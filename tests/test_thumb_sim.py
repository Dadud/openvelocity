"""The Thumb interpreter, on hand-assembled code."""
import pytest

from openvelocity.thumb_sim import SimError, ThumbSim, Unsupported, asm, to_bits, to_float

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


def test_single_precision_arithmetic():
    # vmov s0, r0; vmov s1, r1; <operation>; vmov r0, s0; bx lr
    def calc(high, low, a, b):
        return to_float(run(asm(0xEE00, 0x0A10, 0xEE00, 0x1A90, high, low, 0xEE10, 0x0A10, 0x4770),
                            to_bits(a), to_bits(b)))

    assert calc(0xEE30, 0x0A20, 1.5, 2.25) == 3.75  # vadd.f32 s0, s0, s1
    assert calc(0xEE30, 0x0A60, 1.5, 2.25) == -0.75  # vsub.f32 s0, s0, s1
    assert calc(0xEE20, 0x0A20, 1.5, -2.0) == -3.0  # vmul.f32 s0, s0, s1
    assert calc(0xEE80, 0x0A20, 1.0, 3.0) == to_float(0x3EAAAAAB)  # vdiv.f32 s0, s0, s1
    assert calc(0xEE80, 0x0A20, -1.0, 0.0) == float("-inf")
    assert calc(0xEE00, 0x0A20, 2.0, 3.0) == 8.0  # vmla.f32 s0, s0, s1
    assert calc(0xEE00, 0x0A60, 2.0, 3.0) == -4.0  # vmls.f32 s0, s0, s1
    assert calc(0xEEB0, 0x0AE0, 9.0, -4.0) == 4.0  # vabs.f32 s0, s1
    assert calc(0xEEB1, 0x0AE0, 0.0, 9.0) == 3.0  # vsqrt.f32 s0, s1
    assert calc(0xEEB7, 0x0A00, 0.0, 0.0) == 1.0  # vmov.f32 s0, #1.0
    assert calc(0xEEBF, 0x0A00, 0.0, 0.0) == -1.0  # vmov.f32 s0, #-1.0
    assert calc(0xEEB3, 0x0A04, 0.0, 0.0) == 20.0  # vmov.f32 s0, #20.0


def test_whole_numbers_to_floats_and_back():
    # vmov s0, r0; <operation>; vmov r0, s0; bx lr
    def turn(high, low, bits):
        return run(asm(0xEE00, 0x0A10, high, low, 0xEE10, 0x0A10, 0x4770), bits & 0xFFFFFFFF)

    assert to_float(turn(0xEEB8, 0x0AC0, -7)) == -7.0  # vcvt.f32.s32
    assert to_float(turn(0xEEB8, 0x0A40, 7)) == 7.0  # vcvt.f32.u32
    assert turn(0xEEBD, 0x0AC0, to_bits(-2.9)) == 0xFFFFFFFE  # vcvt.s32.f32, towards zero
    assert turn(0xEEBD, 0x0AC0, to_bits(1e20)) == 0x7FFFFFFF
    assert turn(0xEEBC, 0x0AC0, to_bits(-1.0)) == 0  # vcvt.u32.f32


def test_float_compare_sets_the_flags():
    # vmov s0, r0; vmov s1, r1; vcmp.f32 s0, s1; vmrs flags; ite gt; movgt r0, #1; movle r0, #0; bx lr
    code = asm(0xEE00, 0x0A10, 0xEE00, 0x1A90, 0xEEB4, 0x0A60, 0xEEF1, 0xFA10, 0xBFCC, 0x2001, 0x2000, 0x4770)
    for a, b, want in ((2.0, 1.0, 1), (1.0, 1.0, 0), (-3.0, 1.0, 0), (float("nan"), 1.0, 0)):
        assert run(code, to_bits(a), to_bits(b)) == want


def test_float_load_store_and_long_accumulate():
    # vmov s3, r1; vstr s3, [r0, #4]; vldr s0, [r0, #4]; vmov r0, s0; bx lr
    assert run(asm(0xEE01, 0x1A90, 0xEDC0, 0x1A01, 0xED90, 0x0A01, 0xEE10, 0x0A10, 0x4770), 0x20000000, 77) == 77
    # vpush {s16, s17}; vmov s16, r0; vpop {s16, s17}; vmov r0, s16; bx lr
    assert run(asm(0xED2D, 0x8A02, 0xEE08, 0x0A10, 0xECBD, 0x8A02, 0xEE18, 0x0A10, 0x4770), 5) == 0
    # vmov d1, r0, r1; vmov r0, s3; bx lr
    assert run(asm(0xEC41, 0x0B11, 0xEE11, 0x0A90, 0x4770), 4, 9) == 9
    # umlal r0, r1, r2, r3; mov r0, r1; bx lr: the carry reaches the top half
    assert run(asm(0xFBE2, 0x0103, 0x4608, 0x4770), 0xFFFFFFFF, 5, 1, 1) == 6
