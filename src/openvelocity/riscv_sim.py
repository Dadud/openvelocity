"""A small RV32IMAC interpreter with the QingKe byte and half-word loads (`xwchc`). Anything else raises.

Checked against an independent emulator in `tests/test_riscv_sim.py`. What `read` and `write` reach is up to the caller.
"""
from __future__ import annotations

from .thumb_sim import SimError, Unsupported
from .xwchc import decode as custom

M32 = 0xFFFFFFFF


def signed(value: int, bits: int = 32) -> int:
    return value - (1 << bits) if value >> bits - 1 & 1 else value


class Hart:
    """One core. `csrs` holds what a program may write there; names it doesn't know raise."""

    def __init__(self) -> None:
        self.x, self.pc, self.steps = [0] * 32, 0, 0
        self.csrs: dict[int, int] = {}
        self.reserved: int | None = None

    # -- for the chip around it ----------------------------------------------------------------
    def read(self, addr: int, size: int) -> int:
        raise NotImplementedError

    def write(self, addr: int, size: int, value: int) -> None:
        raise NotImplementedError

    def fetch(self, addr: int) -> int:
        return self.read(addr, 2)

    def system(self, op: int) -> None:
        """ECALL, MRET, WFI and the like."""
        raise Unsupported(f"system instruction {op:#x} at {self.pc:#x}")

    def csr(self, number: int, value: int | None) -> int:
        if number not in self.csrs:
            raise Unsupported(f"control register {number:#x} at {self.pc:#x}")
        old = self.csrs[number]
        if value is not None:
            self.csrs[number] = value
        return old

    # -- one instruction -------------------------------------------------------------------------
    def step(self) -> None:
        pc = self.pc
        op = self.fetch(pc)
        self.steps += 1
        if op & 3 == 3:
            if op & 0x1F == 0x1F:
                raise Unsupported(f"long instruction at {pc:#x}")
            self._next = pc + 4 & M32
            self._word(op | self.fetch(pc + 2 & M32) << 16, pc)
        else:
            self._next = pc + 2 & M32
            self._half(op, pc)
        self.x[0] = 0
        self.pc = self._next

    def _load(self, rd: int, addr: int, size: int, sign: bool) -> None:
        addr &= M32
        if addr & size - 1:
            raise SimError(f"load of {size} bytes from {addr:#x} at {self.pc:#x}")
        value = self.read(addr, size)
        self.x[rd] = signed(value, 8 * size) & M32 if sign else value

    def _store(self, addr: int, size: int, value: int) -> None:
        addr &= M32
        if addr & size - 1:
            raise SimError(f"store of {size} bytes to {addr:#x} at {self.pc:#x}")
        self.write(addr, size, value & (1 << 8 * size) - 1)

    def _word(self, w: int, pc: int) -> None:
        x = self.x
        kind, rd, f3, rs1, rs2, f7 = w & 0x7F, w >> 7 & 31, w >> 12 & 7, w >> 15 & 31, w >> 20 & 31, w >> 25
        imm = signed(w >> 20, 12)
        if kind == 0x13:
            x[rd] = self._simple(f3, x[rs1], imm & M32, self._shift(w, f3, f7), w)
        elif kind == 0x33:
            if f7 == 1:
                x[rd] = multiply(f3, x[rs1], x[rs2])
            elif f7 in (0, 0x20) and (not f7 or f3 in (0, 5)):
                x[rd] = x[rs1] - x[rs2] & M32 if f7 and not f3 else self._simple(f3, x[rs1], x[rs2], bool(f7), w)
            else:
                raise Unsupported(f"{w:#010x} at {pc:#x}")
        elif kind == 0x03 and f3 in (0, 1, 2, 4, 5):
            self._load(rd, x[rs1] + imm, 1 << (f3 & 3), f3 < 2)
        elif kind == 0x23 and f3 < 3:
            self._store(x[rs1] + signed(f7 << 5 | rd, 12), 1 << f3, x[rs2])
        elif kind == 0x63 and f3 not in (2, 3):
            a, b = x[rs1], x[rs2]
            met = (a == b, signed(a) < signed(b), a < b)[max(0, (f3 >> 1) - 1)] if f3 > 1 else a == b
            if met != f3 & 1:
                self._next = pc + signed((w >> 31) << 12 | (w >> 7 & 1) << 11 | (w >> 25 & 63) << 5 | (w >> 8 & 15) << 1, 13) & M32
        elif kind == 0x37:
            x[rd] = w & 0xFFFFF000
        elif kind == 0x17:
            x[rd] = pc + (w & 0xFFFFF000) & M32
        elif kind == 0x6F:
            x[rd] = self._next
            self._next = pc + signed((w >> 31) << 20 | (w >> 12 & 0xFF) << 12 | (w >> 20 & 1) << 11 | (w >> 21 & 0x3FF) << 1, 21) & M32
        elif kind == 0x67 and not f3:
            x[rd], self._next = self._next, x[rs1] + imm & M32 & ~1
        elif kind == 0x0F:
            pass                                             # FENCE: one core, memory in order
        elif kind == 0x73:
            if f3 == 0:
                self.system(w)
            elif f3 == 4:
                raise Unsupported(f"{w:#010x} at {pc:#x}")
            else:
                given = rs1 if f3 & 4 else x[rs1]
                old = self.csr(w >> 20, None)
                if f3 & 3 == 1:
                    self.csr(w >> 20, given)
                elif rs1:
                    self.csr(w >> 20, old | given if f3 & 3 == 2 else old & ~given)
                x[rd] = old
        elif kind == 0x2F and f3 == 2 and not (f7 >> 2 == 2 and rs2):
            self._atomic(f7 >> 2, rd, x[rs1], x[rs2], w)
        else:
            raise Unsupported(f"{w:#010x} at {pc:#x}")

    def _shift(self, w: int, f3: int, f7: int) -> bool:
        if f3 == 1 and f7 or f3 == 5 and f7 not in (0, 0x20):
            raise Unsupported(f"{w:#010x} at {self.pc:#x}")
        return f3 == 5 and bool(f7)

    @staticmethod
    def _simple(f3: int, a: int, b: int, arithmetic: bool, w: int) -> int:
        if f3 == 0:
            return a + b & M32
        if f3 == 1:
            return a << (b & 31) & M32
        if f3 == 2:
            return int(signed(a) < signed(b))
        if f3 == 3:
            return int(a < b)
        if f3 == 4:
            return a ^ b
        if f3 == 5:
            return (signed(a) >> (b & 31)) & M32 if arithmetic else a >> (b & 31)
        return a | b if f3 == 6 else a & b

    def _atomic(self, what: int, rd: int, addr: int, value: int, w: int) -> None:
        if addr & 3:
            raise SimError(f"atomic access to {addr:#x} at {self.pc:#x}")
        if what == 2:
            self.x[rd], self.reserved = self.read(addr, 4), addr
            return
        if what == 3:
            works, self.reserved = self.reserved == addr, None
            if works:
                self.write(addr, 4, value)
            self.x[rd] = int(not works)
            return
        old = self.read(addr, 4)
        a, b = signed(old), signed(value)
        new = {0: old + value, 1: value, 4: old ^ value, 8: old | value, 12: old & value, 16: min(a, b), 20: max(a, b),
               24: min(old, value), 28: max(old, value)}.get(what)
        if new is None:
            raise Unsupported(f"{w:#010x} at {self.pc:#x}")
        self.write(addr, 4, new & M32)
        self.x[rd] = old

    def _half(self, h: int, pc: int) -> None:
        x = self.x
        if own := custom(h):
            name, reg, base, offset = own
            size = 1 if name.endswith("b") or name == "lbu" else 2
            if name[0] == "l":
                self._load(reg, x[base] + offset, size, False)
            else:
                self._store(x[base] + offset, size, x[reg])
            return
        quadrant, f3, rd, rs2 = h & 3, h >> 13, h >> 7 & 31, h >> 2 & 31
        small, other = 8 + (h >> 7 & 7), 8 + (h >> 2 & 7)
        imm = signed(h >> 7 & 32 | h >> 2 & 31, 6)
        bad = Unsupported(f"{h:#06x} at {pc:#x}")
        if quadrant == 0:
            at = (h >> 10 & 7) << 3 | (h >> 6 & 1) << 2 | (h >> 5 & 1) << 6
            if f3 == 0:
                add = (h >> 11 & 3) << 4 | (h >> 7 & 15) << 6 | (h >> 6 & 1) << 2 | (h >> 5 & 1) << 3
                if not add:
                    raise bad
                x[other] = x[2] + add & M32
            elif f3 == 2:
                self._load(other, x[small] + at, 4, False)
            elif f3 == 6:
                self._store(x[small] + at, 4, x[other])
            else:
                raise bad
        elif quadrant == 1:
            if f3 == 0:
                x[rd] = x[rd] + imm & M32
            elif f3 in (1, 5):
                if f3 == 1:
                    x[1] = self._next
                to = (h >> 12 & 1) << 11 | (h >> 11 & 1) << 4 | (h >> 9 & 3) << 8 | (h >> 8 & 1) << 10 | (h >> 7 & 1) << 6 \
                    | (h >> 6 & 1) << 7 | (h >> 3 & 7) << 1 | (h >> 2 & 1) << 5
                self._next = pc + signed(to, 12) & M32
            elif f3 == 2:
                x[rd] = imm & M32
            elif f3 == 3 and rd == 2:
                add = (h >> 12 & 1) << 9 | (h >> 6 & 1) << 4 | (h >> 5 & 1) << 6 | (h >> 3 & 3) << 7 | (h >> 2 & 1) << 5
                if not add:
                    raise bad
                x[2] = x[2] + signed(add, 10) & M32
            elif f3 == 3 and imm:
                x[rd] = imm << 12 & M32
            elif f3 == 4:
                what = h >> 10 & 3
                if what < 3 and h >> 12 & 1 and what != 2:
                    raise bad                                # a shift by 32 or more
                if what == 0:
                    x[small] >>= rs2
                elif what == 1:
                    x[small] = signed(x[small]) >> rs2 & M32
                elif what == 2:
                    x[small] &= imm & M32
                elif h >> 12 & 1:
                    raise bad
                else:
                    a, b = x[small], x[other]
                    x[small] = (a - b & M32, a ^ b, a | b, a & b)[h >> 5 & 3]
            elif f3 > 5:
                if (x[small] == 0) == (f3 == 6):
                    to = (h >> 12 & 1) << 8 | (h >> 10 & 3) << 3 | (h >> 5 & 3) << 6 | (h >> 3 & 3) << 1 | (h >> 2 & 1) << 5
                    self._next = pc + signed(to, 9) & M32
            else:
                raise bad
        elif f3 == 0 and not h >> 12 & 1:
            x[rd] = x[rd] << rs2 & M32
        elif f3 == 2 and rd:
            self._load(rd, x[2] + ((h >> 12 & 1) << 5 | (h >> 4 & 7) << 2 | (h >> 2 & 3) << 6), 4, False)
        elif f3 == 4 and (rd or not rs2) and not (h >> 12 & 1 and not rs2 and not rd):
            if rs2:
                x[rd] = x[rs2] + (x[rd] if h >> 12 & 1 else 0) & M32
            elif not rd:
                raise bad
            else:
                if h >> 12 & 1:
                    after, self._next = self._next, x[rd] & ~1
                    x[1] = after
                else:
                    self._next = x[rd] & ~1
        elif f3 == 6:
            self._store(x[2] + ((h >> 9 & 15) << 2 | (h >> 7 & 3) << 6), 4, x[rs2])
        elif h == 0x9002:
            self.system(0x00100073)
        else:
            raise bad


def multiply(f3: int, a: int, b: int) -> int:
    sa, sb = signed(a), signed(b)
    if f3 < 4:
        return (a * b if not f3 else (sa * sb, sa * b, a * b)[f3 - 1] >> 32) & M32
    if f3 & 1:                    # without signs
        return (a // b if b else M32) if f3 == 5 else (a % b if b else a)
    if not sb:
        return M32 if f3 == 4 else a
    q = abs(sa) // abs(sb) * (-1 if (sa < 0) != (sb < 0) else 1)
    return (q if f3 == 4 else sa - q * sb) & M32
