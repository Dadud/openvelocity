"""A small Thumb-2 (Cortex-M3, M4F) interpreter for testing firmware patches offline.

Pure Python, no device access. It covers the integer and single-precision
instructions the stock wheel code and our patches use, and raises `Unsupported` for anything else rather than guessing.
Timing, interrupts and peripherals are not modelled: peripheral reads return what the
test put there (0 by default) or what its `io` hook returns, so a pass here says nothing about real hardware timing.
"""
from __future__ import annotations

from collections.abc import Callable
import math
import struct

M32 = 0xFFFFFFFF
STOP = 0xFFFFFFFE  # return address that ends a run


class SimError(RuntimeError):
    """The simulated program did something it must not do."""


class Unsupported(SimError):
    """An instruction this interpreter does not implement."""


def _sx(value: int, bits: int) -> int:
    return value - (1 << bits) if value >> (bits - 1) & 1 else value


def _ror(value: int, n: int) -> int:
    n &= 31
    return ((value >> n) | (value << (32 - n))) & M32 if n else value


def _mapped(addr: int) -> bool:
    """RAM, peripherals, or the core's own registers."""
    return (0x20000000 <= addr < 0x20010000 or 0x40000000 <= addr < 0x60000000
            or 0xE000E000 <= addr < 0xE000F000)


def to_float(bits: int) -> float:
    return struct.unpack("<f", struct.pack("<I", bits))[0]


def to_bits(value: float) -> int:
    """The nearest single-precision number, as the FPU stores it."""
    if math.isnan(value):
        return 0x7FC00000
    try:
        return struct.unpack("<I", struct.pack("<f", value))[0]
    except OverflowError:
        return 0x7F800000 | (0x80000000 if value < 0 else 0)


def _divide(a: float, b: float) -> float:
    if b:
        return a / b
    return math.nan if not a or math.isnan(a) else math.copysign(math.inf, a) * math.copysign(1, b)


class ThumbSim:
    def __init__(self, flash: bytes, base: int, *, sp: int = 0x2000F700):
        self.base, self.flash = base, bytes(flash)
        self.ram: dict[int, int] = {}
        self.r = [0] * 16
        self.r[13] = sp
        self.s = [0] * 32  # floating-point registers, as stored bits
        self.fp_flags = (False,) * 4
        self.n = self.z = self.c = self.v = False
        self.io: Callable[[int, int], int] | None = None  # (register address, stored value)
        self.stubs: dict[int, Callable[[ThumbSim], int | None]] = {}
        self.writes: list[tuple[int, int, int]] = []  # (address, size, value)
        self.steps = 0
        self._it: list[int] = []

    # -- memory ---------------------------------------------------------------
    def read(self, addr: int, size: int) -> int:
        addr &= M32
        if size > 1 and addr % size:
            raise SimError(f"unaligned {size}-byte read at {addr:#x}")
        off = addr - self.base
        if 0 <= off and off + size <= len(self.flash):
            return int.from_bytes(self.flash[off:off + size], "little")
        if not _mapped(addr):
            raise SimError(f"read outside flash, RAM and peripherals: {addr:#x}")
        if self.io is not None and addr >= 0x40000000:
            word = self.io(addr & ~3, sum(self.ram.get((addr & ~3) + i, 0) << (8 * i) for i in range(4)))
            return word >> (8 * (addr & 3)) & ((1 << (8 * size)) - 1)
        return sum(self.ram.get(addr + i, 0) << (8 * i) for i in range(size))

    def write(self, addr: int, size: int, value: int) -> None:
        addr &= M32
        if size > 1 and addr % size:
            raise SimError(f"unaligned {size}-byte write at {addr:#x}")
        if not _mapped(addr):
            raise SimError(f"write outside RAM and peripherals: {addr:#x}")
        value &= (1 << (8 * size)) - 1
        for i in range(size):
            self.ram[addr + i] = value >> (8 * i) & 0xFF
        self.writes.append((addr, size, value))

    # -- running --------------------------------------------------------------
    def call(self, addr: int, *args: int, limit: int = 100_000) -> int:
        for i, a in enumerate(args):
            self.r[i] = a & M32
        self.r[14] = STOP | 1
        self.run(addr, STOP, limit)
        return self.r[0]

    def run(self, start: int, stop: int, limit: int = 100_000) -> None:
        """Execute from `start` until the program counter reaches `stop`."""
        self.r[15] = start & ~1
        for _ in range(limit):
            pc = self.r[15]
            if pc == stop & ~1:
                return
            if pc in self.stubs:
                out = self.stubs[pc](self)
                if out is not None:
                    self.r[0] = out & M32
                self.r[15] = self.r[14] & ~1
                continue
            self.step()
        raise SimError(f"no end after {limit} steps (pc {self.r[15]:#x})")

    def _cond(self, cond: int) -> bool:
        base = (self.z, self.c, self.n, self.v, self.c and not self.z, self.n == self.v,
                self.n == self.v and not self.z, True)[cond >> 1]
        return base if cond == 14 or not cond & 1 else not base

    def _add(self, a: int, b: int, carry: int, flags: bool) -> int:
        total = a + b + carry
        out = total & M32
        if flags:
            self.n, self.z, self.c = bool(out >> 31), out == 0, total > M32
            self.v = bool(~(a ^ b) & (a ^ out) & 0x80000000)
        return out

    def _nz(self, out: int, flags: bool, carry: bool | None = None) -> int:
        if flags:
            self.n, self.z = bool(out >> 31), out == 0
            if carry is not None:
                self.c = carry
        return out

    def _shift(self, val: int, kind: int, amount: int, imm: bool = True) -> tuple[int, bool]:
        """Return (result, carry out). `imm` applies the immediate-form special cases."""
        if imm and amount == 0:
            if kind == 0:
                return val, self.c
            if kind == 3:  # RRX
                return (val >> 1 | int(self.c) << 31), bool(val & 1)
            amount = 32
        if amount == 0:
            return val, self.c
        if kind == 0:
            wide = val << amount if amount < 64 else 0
            return wide & M32, bool(wide >> 32 & 1)
        if kind == 1:
            return (val >> amount if amount < 64 else 0), bool(amount <= 32 and val >> (amount - 1) & 1)
        if kind == 2:
            s, amount = _sx(val, 32), min(amount, 32)
            return (s >> amount) & M32, bool(s >> (amount - 1) & 1)
        out = _ror(val, amount)
        return out, bool(out >> 31)

    def _get(self, reg: int) -> int:
        return (self.r[15] + 4) & M32 if reg == 15 else self.r[reg]

    def _jump(self, addr: int) -> None:
        if not addr & 1:
            raise SimError(f"jump to a non-Thumb address {addr:#x}")
        self.r[15] = addr & ~1

    def fetch(self, pc: int) -> int:
        return self.read(pc, 2)

    def step(self) -> None:
        self.steps += 1
        pc = self.r[15]
        op = self.fetch(pc)
        wide = op >> 11 in (0b11101, 0b11110, 0b11111)
        self._next = pc + (4 if wide else 2)
        inside_it = bool(self._it)
        if inside_it and not self._cond(self._it.pop(0)):
            self.r[15] = self._next
            return
        before = pc
        self._branched = False
        if wide:
            self._wide(op, self.fetch(pc + 2), pc)
        else:
            self._narrow(op, pc, not inside_it)
        if not self._branched:
            if self.r[15] != before:
                raise Unsupported(f"{op:#06x} at {pc:#x} uses the program counter as a result")
            self.r[15] = self._next

    def _go(self, addr: int, exchange: bool = False) -> None:
        self._branched = True
        if exchange:
            self._jump(addr)
        else:
            self.r[15] = addr & M32 & ~1

    # -- 16-bit instructions ----------------------------------------------------
    def _narrow(self, op: int, pc: int, s: bool) -> None:
        r = self.r
        top = op >> 11
        rd, rn, rm = op & 7, op >> 3 & 7, op >> 6 & 7
        imm8, r8 = op & 0xFF, op >> 8 & 7
        if top < 3:
            out, carry = self._shift(r[rn], top, op >> 6 & 31)
            r[rd] = self._nz(out, s, carry)
        elif top == 3:
            b = rm if op >> 10 & 1 else r[rm]
            r[rd] = self._add(r[rn], ~b & M32, 1, s) if op >> 9 & 1 else self._add(r[rn], b, 0, s)
        elif top == 4:
            r[r8] = self._nz(imm8, s)
        elif top == 5:
            self._add(r[r8], ~imm8 & M32, 1, True)
        elif top == 6:
            r[r8] = self._add(r[r8], imm8, 0, s)
        elif top == 7:
            r[r8] = self._add(r[r8], ~imm8 & M32, 1, s)
        elif op >> 10 == 0b010000:
            self._alu(op >> 6 & 15, rd, rn, s)
        elif op >> 10 == 0b010001:
            hd, hm = (op >> 4 & 8) | rd, op >> 3 & 15
            kind = op >> 8 & 3
            if kind == 3:
                target = self._get(hm)
                if op >> 7 & 1:
                    r[14] = self._next | 1
                self._go(target, True)
                return
            if kind == 1:
                self._add(self._get(hd), ~self._get(hm) & M32, 1, True)
                return
            val = self._get(hm) if kind == 2 else (self._get(hd) + self._get(hm)) & M32
            if hd == 15:
                self._go(val)
            else:
                r[hd] = val
        elif top == 9:
            r[r8] = self.read(((pc + 4) & ~3) + imm8 * 4, 4)
        elif op >> 12 == 5:
            addr, kind = r[rn] + r[rm], op >> 9 & 7
            if kind < 3:
                self.write(addr, (4, 2, 1)[kind], r[rd])
            else:
                size = {3: 1, 4: 4, 5: 2, 6: 1, 7: 2}[kind]
                val = self.read(addr, size)
                r[rd] = _sx(val, size * 8) & M32 if kind in (3, 7) else val
        elif op >> 13 == 3 or op >> 12 == 8:
            size = 2 if op >> 12 == 8 else 1 if op >> 12 & 1 else 4
            addr = r[rn] + (op >> 6 & 31) * size
            if op >> 11 & 1:
                r[rd] = self.read(addr, size)
            else:
                self.write(addr, size, r[rd])
        elif op >> 12 == 9:
            if op >> 11 & 1:
                r[r8] = self.read(r[13] + imm8 * 4, 4)
            else:
                self.write(r[13] + imm8 * 4, 4, r[r8])
        elif op >> 12 == 10:
            r[r8] = (r[13] if op >> 11 & 1 else (pc + 4) & ~3) + imm8 * 4
        elif op >> 8 == 0xB0:
            delta = (op & 0x7F) * 4
            r[13] = (r[13] - delta if op >> 7 & 1 else r[13] + delta) & M32
        elif op & 0xF500 == 0xB100:
            if (r[rd] == 0) != bool(op >> 11 & 1):
                self._go(pc + 4 + ((op >> 3 & 0x1F) | (op >> 4 & 0x20)) * 2)
        elif op >> 8 == 0xB2:
            val = r[rn]
            r[rd] = (_sx(val & 0xFFFF, 16) & M32, _sx(val & 0xFF, 8) & M32, val & 0xFFFF, val & 0xFF)[op >> 6 & 3]
        elif op >> 8 == 0xBA and op >> 6 & 3 != 2:  # rev, rev16, revsh
            b = r[rn].to_bytes(4, "little")
            r[rd] = (int.from_bytes(b, "big"), int.from_bytes(bytes((b[1], b[0], b[3], b[2])), "little"), 0,
                     _sx(b[0] << 8 | b[1], 16) & M32)[op >> 6 & 3]
        elif op & 0xFE00 == 0xB400:
            self._push([i for i in range(8) if op >> i & 1] + ([14] if op >> 8 & 1 else []))
        elif op & 0xFE00 == 0xBC00:
            self._pop([i for i in range(8) if op >> i & 1] + ([15] if op >> 8 & 1 else []))
        elif op in (0xB662, 0xB672):
            pass  # cpsie i, cpsid i: nothing interrupts a program here. `vwheel.core` does it for real
        elif op & 0xFF00 == 0xBF00:
            mask, first = op & 15, op >> 4 & 15
            if mask:
                n = 4 - (mask & -mask).bit_length() + 1
                self._it = [first] + [(first & 14) | (mask >> (3 - i) & 1) for i in range(n - 1)]
        elif op >> 12 == 12:
            self._multiple(r8, imm8, bool(op >> 11 & 1), not (op >> 11 & 1 and imm8 >> r8 & 1), True)
        elif op >> 12 == 13 and op >> 8 & 15 < 14:
            if self._cond(op >> 8 & 15):
                self._go(pc + 4 + _sx(imm8, 8) * 2)
        elif top == 0b11100:
            self._go(pc + 4 + _sx(op & 0x7FF, 11) * 2)
        else:
            raise Unsupported(f"{op:#06x} at {pc:#x}")

    def _push(self, regs: list[int]) -> None:
        self.r[13] = (self.r[13] - 4 * len(regs)) & M32
        for i, reg in enumerate(regs):
            self.write(self.r[13] + 4 * i, 4, self.r[reg])

    def _pop(self, regs: list[int]) -> None:
        vals = [self.read(self.r[13] + 4 * i, 4) for i in range(len(regs))]
        self.r[13] = (self.r[13] + 4 * len(regs)) & M32
        for reg, val in zip(regs, vals):
            if reg == 15:
                self._go(val, True)
            else:
                self.r[reg] = val

    def _alu(self, kind: int, rd: int, rm: int, s: bool) -> None:
        r, a, b = self.r, self.r[rd], self.r[rm]
        if kind in (2, 3, 4, 7):
            out, carry = self._shift(a, {2: 0, 3: 1, 4: 2, 7: 3}[kind], b & 0xFF, imm=False)
            r[rd] = self._nz(out, s, carry)
        elif kind == 5:
            r[rd] = self._add(a, b, int(self.c), s)
        elif kind == 6:
            r[rd] = self._add(a, ~b & M32, int(self.c), s)
        elif kind == 8:
            self._nz(a & b, True)
        elif kind == 9:
            r[rd] = self._add(~b & M32, 0, 1, s)
        elif kind == 10:
            self._add(a, ~b & M32, 1, True)
        elif kind == 11:
            self._add(a, b, 0, True)
        else:
            r[rd] = self._nz({0: a & b, 1: a ^ b, 12: a | b, 13: a * b & M32,
                              14: a & ~b & M32, 15: ~b & M32}[kind], s)

    # -- 32-bit instructions ----------------------------------------------------
    def _wide(self, h1: int, h2: int, pc: int) -> None:
        r = self.r
        rn, rd, rt, rm = h1 & 15, h2 >> 8 & 15, h2 >> 12, h2 & 15
        s = bool(h1 >> 4 & 1)
        if h1 >> 10 == 0b111011 and h2 >> 9 & 7 == 5:
            self._float(h1, h2, pc)
        elif h1 >> 11 == 0b11110 and h2 >> 15:
            self._wide_branch(h1, h2, pc)
        elif h1 >> 11 == 0b11110 and not h1 >> 9 & 1:  # modified immediate
            enc = (h1 >> 10 & 1) << 11 | (h2 >> 12 & 7) << 8 | h2 & 0xFF
            carry = None
            if enc >> 10 == 0:
                b = enc & 0xFF
                imm = (b, b * 0x00010001, b * 0x01000100, b * 0x01010101)[enc >> 8 & 3]
            else:
                imm = _ror(0x80 | enc & 0x7F, enc >> 7)
                carry = bool(imm >> 31)
            self._data(h1 >> 5 & 15, rn, rd, imm, carry, s)
        elif h1 >> 11 == 0b11110:  # plain immediate, bit fields
            kind = h1 >> 4 & 31
            imm16 = (h1 & 15) << 12 | (h1 >> 10 & 1) << 11 | (h2 >> 12 & 7) << 8 | h2 & 0xFF
            lsb, low = (h2 >> 12 & 7) << 2 | h2 >> 6 & 3, h2 & 31
            if kind in (0, 10):
                src = (pc + 4) & ~3 if rn == 15 else r[rn]
                r[rd] = (src + (imm16 & 0xFFF) * (1 if kind == 0 else -1)) & M32
            elif kind == 4:
                r[rd] = imm16
            elif kind == 12:
                r[rd] = r[rd] & 0xFFFF | imm16 << 16
            elif kind == 22 and low >= lsb:
                mask = ((1 << (low - lsb + 1)) - 1) << lsb
                r[rd] = r[rd] & ~mask & M32 | ((r[rn] << lsb) & mask if rn != 15 else 0)
            elif kind in (20, 28):
                val = r[rn] >> lsb & ((1 << (low + 1)) - 1)
                r[rd] = _sx(val, low + 1) & M32 if kind == 20 else val
            elif kind in (16, 18, 24, 26) and (lsb or not kind & 2):  # SSAT, USAT; not SSAT16, USAT16
                val = _sx(self._shift(r[rn], kind & 2, lsb)[0], 32)
                least, most = (0, (1 << low) - 1) if kind & 8 else (-1 << low, (1 << low) - 1)
                r[rd] = min(max(val, least), most) & M32
            else:
                raise Unsupported(f"{h1:#06x} {h2:#06x} at {pc:#x}")
        elif h1 >> 9 == 0b1110101:  # shifted register
            out, carry = self._shift(r[rm], h2 >> 4 & 3, (h2 >> 12 & 7) << 2 | h2 >> 6 & 3)
            self._data(h1 >> 5 & 15, rn, rd, out, carry, s)
        elif h1 & 0xFFF0 == 0xE8D0 and h2 & 0xFFE0 == 0xF000:  # TBB, TBH
            size = 2 if h2 >> 4 & 1 else 1
            self._go(pc + 4 + 2 * self.read(self._get(rn) + r[rm] * size, size))
        elif h1 & 0xFE40 == 0xE840:  # LDRD, STRD
            if not h1 & 0x0120:  # the exclusive-access instructions share this space
                raise Unsupported(f"{h1:#06x} {h2:#06x} at {pc:#x}")
            offset = (h2 & 0xFF) * 4 * (1 if h1 >> 7 & 1 else -1)
            src = (pc + 4) & ~3 if rn == 15 else r[rn]
            addr = src + offset if h1 >> 8 & 1 else src
            if s:
                r[rt], r[rd] = self.read(addr, 4), self.read(addr + 4, 4)
            else:
                self.write(addr, 4, r[rt])
                self.write(addr + 4, 4, r[rd])
            if h1 >> 5 & 1:
                r[rn] = (src + offset) & M32
        elif h1 & 0xFFD0 == 0xE890 or h1 & 0xFFD0 == 0xE910:  # LDMIA, LDMDB
            self._multiple(rn, h2, True, h1 >> 5 & 1, h1 & 0xFFD0 == 0xE890)
        elif h1 & 0xFFD0 == 0xE880 or h1 & 0xFFD0 == 0xE900:  # STMIA, STMDB
            self._multiple(rn, h2, False, h1 >> 5 & 1, h1 & 0xFFD0 == 0xE880)
        elif h1 >> 9 == 0b1111100:
            self._single(h1, h2, pc)
        elif h1 >> 7 == 0b111110100 and h2 >> 12 == 15 and h2 >> 4 & 15 == 0:
            out, carry = self._shift(r[rn], h1 >> 5 & 3, r[rm] & 0xFF, imm=False)
            r[rd] = self._nz(out, s, carry)
        elif h1 >> 7 == 0b111110100 and h2 >> 12 == 15 and h2 >> 6 & 3 == 2:  # SXTH, UXTH, SXTB, UXTB, or added to rn
            add = 0 if rn == 15 else r[rn]
            val = _ror(r[rm], (h2 >> 4 & 3) * 8)
            kind = h1 >> 4 & 7
            if kind not in (0, 1, 4, 5):
                raise Unsupported(f"{h1:#06x} {h2:#06x} at {pc:#x}")
            r[rd] = {0: _sx(val & 0xFFFF, 16), 1: val & 0xFFFF,
                     4: _sx(val & 0xFF, 8), 5: val & 0xFF}[kind] + add & M32
        elif h1 & 0xFFF0 == 0xFAB0 and h2 & 0xF0F0 == 0xF080:  # CLZ
            r[rd] = 32 - r[rm].bit_length()
        elif h1 & 0xFFF0 == 0xFA90 and h2 & 0xF0E0 == 0xF080:  # REV, REV16
            r[rd] = int.from_bytes(r[rm].to_bytes(4, "little"), "big")
            if h2 >> 4 & 1:
                r[rd] = _ror(r[rd], 16)
        elif h1 & 0xFF90 == 0xFB80 and h2 >> 4 & 15 == 0:  # SMULL, UMULL, SMLAL, UMLAL
            a, b = r[rn], r[rm]
            if not h1 >> 5 & 1:
                a, b = _sx(a, 32), _sx(b, 32)
            total = a * b + ((r[rd] << 32 | r[rt]) if h1 >> 6 & 1 else 0)
            r[rt], r[rd] = total & M32, total >> 32 & M32
        elif h1 & 0xFFF0 == 0xFB00 and h2 >> 4 & 15 in (0, 1):
            acc = 0 if rt == 15 else r[rt]
            prod = r[rn] * r[rm]
            r[rd] = (acc - prod if h2 >> 4 & 1 else acc + prod) & M32
        elif h1 & 0xFFF0 == 0xFB10 and h2 >> 6 & 3 == 0:  # SMULxy, SMLAxy: 16-bit halves. The Q flag isn't kept
            acc = 0 if rt == 15 else r[rt]
            halves = (_sx(r[reg] >> 16 * top & 0xFFFF, 16) for reg, top in ((rn, h2 >> 5 & 1), (rm, h2 >> 4 & 1)))
            r[rd] = (next(halves) * next(halves) + acc) & M32
        elif h1 & 0xFFD0 == 0xFB90 and h2 >> 4 & 15 == 15:
            a, b = r[rn], r[rm]
            if not h1 >> 5 & 1:
                a, b = _sx(a, 32), _sx(b, 32)
            q = abs(a) // abs(b) if b else 0
            r[rd] = (-q if (a < 0) != (b < 0) else q) & M32
        else:
            raise Unsupported(f"{h1:#06x} {h2:#06x} at {pc:#x}")

    def _float(self, h1: int, h2: int, pc: int) -> None:
        r, fp = self.r, self.s
        rn, rt, double = h1 & 15, h2 >> 12, h2 >> 8 & 1
        d = rt << 1 | h1 >> 6 & 1
        if h1 >> 9 == 0b1110110 and h1 & 0x01A0:  # VLDR, VSTR, VLDM, VSTM
            count, up, back, load = h2 & 0xFF, h1 >> 7 & 1, h1 >> 5 & 1, h1 >> 4 & 1
            first = (h1 >> 6 & 1) << 5 | rt << 1 if double else d
            src = (pc + 4) & ~3 if rn == 15 else r[rn]
            moved = src + count * (4 if up else -4)
            single = h1 >> 8 & 1 and not back
            addr = moved if single or not up else src
            many = 1 + double if single else count & ~double
            if first + many > 32:
                raise Unsupported(f"float registers past the last one at {pc:#x}")
            for i in range(many):
                if load:
                    fp[first + i] = self.read(addr + 4 * i, 4)
                else:
                    self.write(addr + 4 * i, 4, fp[first + i])
            if back:
                r[rn] = moved & M32
            return
        n, m, op = rn << 1 | h2 >> 7 & 1, (h2 & 15) << 1 | h2 >> 5 & 1, h2 >> 6 & 1
        if h1 & 0xFFE0 == 0xEC40 and h2 & 0xD0 == 0x10:  # VMOV, two registers at once
            first = (m & 1) << 5 | m & 30 if double else m
            if h1 >> 4 & 1:
                r[rt], r[rn] = fp[first], fp[first + 1]
            else:
                fp[first], fp[first + 1] = r[rt], r[rn]
            return
        if double or h1 >> 8 != 0xEE:
            raise Unsupported(f"{h1:#06x} {h2:#06x} at {pc:#x}")
        if h2 >> 4 & 1:
            if h1 & 0xFFE0 == 0xEE00:  # VMOV to and from a core register
                if h1 >> 4 & 1:
                    r[rt] = fp[n]
                else:
                    fp[n] = r[rt]
            elif h1 == 0xEEF1 and rt == 15:  # VMRS to the flags
                self.n, self.z, self.c, self.v = self.fp_flags
            else:
                raise Unsupported(f"{h1:#06x} {h2:#06x} at {pc:#x}")
            return
        kind = (h1 >> 7 & 1) << 2 | h1 >> 4 & 3
        x, y, acc = to_float(fp[n]), to_float(fp[m]), to_float(fp[d])
        if kind == 0:  # VMLA, VMLS: rounded twice, as the chip does
            fp[d] = to_bits(acc + to_float(to_bits(x * y)) * (-1 if op else 1))
        elif kind == 1:  # VNMLS, VNMLA
            fp[d] = to_bits(-acc + to_float(to_bits(x * y)) * (-1 if op else 1))
        elif kind == 2:
            fp[d] = to_bits(-(x * y) if op else x * y)
        elif kind == 3:
            fp[d] = to_bits(x - y if op else x + y)
        elif kind == 4 and not op:
            fp[d] = to_bits(_divide(x, y))
        elif kind == 7:
            self._float_other(h1, h2, pc, d, m)
        else:
            raise Unsupported(f"{h1:#06x} {h2:#06x} at {pc:#x}")

    def _float_other(self, h1: int, h2: int, pc: int, d: int, m: int) -> None:
        fp, what, top = self.s, h1 & 15, h2 >> 7 & 1
        if not h2 >> 6 & 1:  # VMOV with a built-in number
            imm = what << 4 | h2 & 15
            fp[d] = (imm >> 7) << 31 | (0b011111 if imm >> 6 & 1 else 0b100000) << 25 | (imm & 0x3F) << 19
        elif what == 0:
            fp[d] = fp[m] & 0x7FFFFFFF if top else fp[m]
        elif what == 1:
            val = to_float(fp[m])
            fp[d] = to_bits(math.sqrt(val) if val >= 0 else math.nan) if top else fp[m] ^ 0x80000000
        elif what in (4, 5):
            a, b = to_float(fp[d]), 0.0 if what == 5 else to_float(fp[m])
            unordered = math.isnan(a) or math.isnan(b)
            self.fp_flags = (a < b, a == b, unordered or a >= b, unordered)
        elif what == 8:
            fp[d] = to_bits(float(_sx(fp[m], 32) if top else fp[m]))
        elif what in (12, 13) and top:  # to a whole number, towards zero, held at the limits
            val = to_float(fp[m])
            least, most = (0, M32) if what == 12 else (-0x80000000, 0x7FFFFFFF)
            whole = 0 if math.isnan(val) else int(max(min(val, most), least))
            fp[d] = whole & M32
        else:
            raise Unsupported(f"{h1:#06x} {h2:#06x} at {pc:#x}")

    def _wide_branch(self, h1: int, h2: int, pc: int) -> None:
        sign, j1, j2 = h1 >> 10 & 1, h2 >> 13 & 1, h2 >> 11 & 1
        if h2 >> 12 & 1 or h2 >> 14 & 1:  # B.W T4, BL
            off = _sx(sign << 24 | (1 - (j1 ^ sign)) << 23 | (1 - (j2 ^ sign)) << 22
                      | (h1 & 0x3FF) << 12 | (h2 & 0x7FF) << 1, 25)
            if h2 >> 14 & 1:
                if not h2 >> 12 & 1:
                    raise Unsupported(f"BLX immediate at {pc:#x}")
                self.r[14] = self._next | 1
            self._go(pc + 4 + off)
        elif h1 >> 6 & 15 < 14:
            if self._cond(h1 >> 6 & 15):
                self._go(pc + 4 + _sx(sign << 20 | j2 << 19 | j1 << 18
                                      | (h1 & 0x3F) << 12 | (h2 & 0x7FF) << 1, 21))
        elif h1 & 0xFFF0 not in (0xF3B0, 0xF3A0):  # barriers and hints do nothing here
            raise Unsupported(f"{h1:#06x} {h2:#06x} at {pc:#x}")

    def _data(self, kind: int, rn: int, rd: int, b: int, carry: bool | None, s: bool) -> None:
        if (rn == 15 and kind not in (2, 3)) or (rd == 15 and not (s and kind in (0, 4, 8, 13))):
            raise Unsupported(f"data-processing op {kind} on the program counter at {self.r[15]:#x}")
        a = 0 if rn == 15 else self.r[rn]
        if kind in (0, 1, 2, 3, 4):
            if kind in (2, 3) and rn == 15:
                out = b if kind == 2 else ~b & M32
            else:
                out = {0: a & b, 1: a & ~b, 2: a | b, 3: a | ~b & M32, 4: a ^ b}[kind] & M32
            self._nz(out, s, carry)
        elif kind == 8:
            out = self._add(a, b, 0, s)
        elif kind == 10:
            out = self._add(a, b, int(self.c), s)
        elif kind == 11:
            out = self._add(a, ~b & M32, int(self.c), s)
        elif kind == 13:
            out = self._add(a, ~b & M32, 1, s)
        elif kind == 14:
            out = self._add(~a & M32, b, 1, s)
        else:
            raise Unsupported(f"data-processing op {kind} at {self.r[15]:#x}")
        if rd != 15:  # rd 15 is the compare and test form
            self.r[rd] = out

    def _multiple(self, rn: int, mask: int, load: bool, back: int, up: bool) -> None:
        regs = [i for i in range(16) if mask >> i & 1]
        start = self.r[rn] if up else self.r[rn] - 4 * len(regs)
        end = (self.r[rn] + 4 * len(regs) if up else start) & M32
        vals = [self.read(start + 4 * i, 4) if load else self.r[reg] for i, reg in enumerate(regs)]
        if back:
            self.r[rn] = end
        for i, (reg, val) in enumerate(zip(regs, vals)):
            if not load:
                self.write(start + 4 * i, 4, val)
            elif reg == 15:
                self._go(val, True)
            else:
                self.r[reg] = val

    def _single(self, h1: int, h2: int, pc: int) -> None:
        r, rn, rt = self.r, h1 & 15, h2 >> 12
        size, load, signed = 1 << (h1 >> 5 & 3), h1 >> 4 & 1, h1 >> 8 & 1
        if size == 8 or signed and not load:
            raise Unsupported(f"{h1:#06x} {h2:#06x} at {pc:#x}")
        if load and rt == 15 and size < 4:  # PLD, PLI: hints that touch nothing
            return
        src, write_back = r[rn], None
        if rn == 15:
            addr = ((pc + 4) & ~3) + (h2 & 0xFFF) * (1 if h1 >> 7 & 1 else -1)
        elif h1 >> 7 & 1:
            addr = src + (h2 & 0xFFF)
        elif h2 >> 11 & 1:
            moved = src + (h2 & 0xFF) * (1 if h2 >> 9 & 1 else -1)
            addr = moved if h2 >> 10 & 1 else src
            write_back = moved if h2 >> 8 & 1 else None
        else:
            addr = src + (r[h2 & 15] << (h2 >> 4 & 3))
        if load:
            val = self.read(addr, size)
            val = _sx(val, 8 * size) & M32 if signed else val
        else:
            self.write(addr, size, r[rt])
        if write_back is not None:
            r[rn] = write_back & M32
        if load and rt == 15:
            self._go(val, True)
        elif load:
            r[rt] = val


def load_words(sim: ThumbSim, addr: int, data: bytes) -> None:
    """Put bytes into simulated RAM without recording them as program writes."""
    for i, b in enumerate(data):
        sim.ram[addr + i] = b


def asm(*halfwords: int) -> bytes:
    """Pack hand-assembled halfwords (test helper)."""
    return struct.pack(f"<{len(halfwords)}H", *halfwords)
