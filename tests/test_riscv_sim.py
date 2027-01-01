"""The RISC-V interpreter against an independent emulator, and its refusals."""
from __future__ import annotations

import random

import pytest

from openvelocity.riscv_sim import M32, Hart, multiply
from openvelocity.thumb_sim import SimError, Unsupported
from openvelocity.xwchc import decode

CODE, DATA, SIZE = 0x1000, 0x20000000, 0x2000


class Small(Hart):
    def __init__(self):
        super().__init__()
        self.code, self.data = bytearray(0x1000), bytearray(SIZE)

    def _place(self, addr, size):
        for base, memory in ((CODE, self.code), (DATA, self.data)):
            if base <= addr <= base + len(memory) - size:
                return memory, addr - base
        raise SimError(hex(addr))

    def read(self, addr, size):
        memory, at = self._place(addr, size)
        return int.from_bytes(memory[at:at + size], "little")

    def write(self, addr, size, value):
        memory, at = self._place(addr, size)
        if memory is self.code:
            raise SimError("write to the program")
        memory[at:at + size] = value.to_bytes(size, "little")


def test_random_instructions_against_an_independent_emulator():
    uc = pytest.importorskip("unicorn")
    rv = pytest.importorskip("unicorn.riscv_const")
    regs = [getattr(rv, f"UC_RISCV_REG_X{i}") for i in range(32)]
    rng, h = random.Random(5), Small()
    mu = uc.Uc(uc.UC_ARCH_RISCV, uc.UC_MODE_RISCV32)
    mu.mem_map(CODE, 0x1000)
    mu.mem_map(DATA, SIZE)
    opcodes, same, seen = (0x13, 0x33, 0x03, 0x23, 0x63, 0x37, 0x17, 0x6F, 0x67, 0x2F), 0, set()
    for _ in range(40_000):
        if rng.random() < 0.55:
            word = rng.getrandbits(32) & ~0x7F | rng.choice(opcodes)
            if word & 0x7F in (0x33, 0x13) and rng.random() < 0.8:
                word = word & 0x01FFFFFF | rng.choice((0, 1, 0x20)) << 25
            if word & 0x7F == 0x2F:
                word = word & 0x07FF8FFF | 0x2000 | rng.choice((0, 1, 2, 4, 8, 12, 16, 20, 24, 28)) << 27
        else:
            word = rng.getrandbits(16)
            if word & 3 == 3 or decode(word) or word >> 13 in (1, 5) and word & 3 != 1 or word >> 13 in (3, 7) and word & 1 == 0:
                continue        # WCH's own, and the float ones they replace
            word |= 0x0001 << 16
        x = [0] + [rng.choice((DATA + 4 * rng.randrange(0x100, 0x600), rng.getrandbits(32), rng.randrange(40), 0x80000000, M32)) for _ in range(31)]
        data = rng.randbytes(64) * (SIZE // 64)
        h.code[0x800:0x804] = word.to_bytes(4, "little")
        h.x, h.pc, h.data[:], h.reserved = list(x), CODE + 0x800, data, None
        try:
            h.step()
        except (SimError, Unsupported):
            continue
        if not CODE <= h.pc < CODE + 0xFFC:
            continue            # the other one can't stop there
        mu.mem_write(CODE, bytes(h.code))
        mu.ctl_remove_cache(CODE, CODE + 0x1000)
        mu.mem_write(DATA, data)
        for r, v in zip(regs[1:], x[1:]):
            mu.reg_write(r, v)
        try:
            mu.emu_start(CODE + 0x800, 0, count=1)
        except uc.UcError as problem:
            raise AssertionError(f"{word:#x} is refused over there") from problem
        assert [mu.reg_read(r) & M32 for r in regs[1:]] == h.x[1:], hex(word)
        assert mu.reg_read(rv.UC_RISCV_REG_PC) & M32 == h.pc, hex(word)
        assert bytes(mu.mem_read(DATA, SIZE)) == h.data, hex(word)
        same += 1
        seen.add((word & 0x7F, word >> 12 & 7, word >> 25 if word & 0x7F == 0x33 else 0) if word & 3 == 3 else (word & 3, word >> 13 & 7))
    assert same > 10_000 and len(seen) > 55


@pytest.mark.parametrize("word, change", [(0x21C8, ("x10", 0x5A)), (0xA1C8, ("byte", 0x77))])
def test_wchs_own_byte_instructions(word, change):
    h = Small()
    op, reg, base, offset = decode(word)
    h.code[:2] = word.to_bytes(2, "little")
    h.pc, h.x[base], h.x[reg] = CODE, DATA + 16, 0x1277
    h.data[16 + offset] = 0x5A
    h.step()
    assert (h.x[reg] if change[0] == "x10" else h.data[16 + offset]) == change[1] and h.pc == CODE + 2


def test_dividing_by_zero_and_overflowing():
    assert multiply(4, 7, 0) == multiply(5, 7, 0) == M32 and multiply(6, 7, 0) == multiply(7, 7, 0) == 7
    assert multiply(4, 0x80000000, M32) == 0x80000000 and multiply(6, 0x80000000, M32) == 0


@pytest.mark.parametrize("word", [0x0000, 0x00000053, 0x0020_0073, 0x3000_2073, 0x0200_5013 | 1 << 26])
def test_what_it_does_not_know_stops_it(word):
    h = Small()
    h.code[:4], h.pc = word.to_bytes(4, "little"), CODE
    with pytest.raises(Unsupported):
        h.step()
