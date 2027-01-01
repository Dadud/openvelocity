"""Straight runs of instructions, translated to Python once and then reused. Only for speed.

`thumb_sim` and `core` say what an instruction does. This repeats the common ones in a faster form, so
it could be wrong where they are right: `tests/test_vwheel.py` runs both ways side by side and wants every
register, flag, byte and picosecond to agree. Anything unusual ends a run and is left to `core`.

A run is only entered when no interrupt, event or other chip can get in between. It stops right after
any access to a peripheral and any store to flash, because those can change what comes next.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from ..thumb_sim import M32, _ror, _sx

if TYPE_CHECKING:
    from .core import Core

LONGEST = 48
Block = tuple[Callable, int]
CONDITIONS = ("c.z", "not c.z", "c.c", "not c.c", "c.n", "not c.n", "c.v", "not c.v", "c.c and not c.z", "not c.c or c.z",
              "c.n==c.v", "c.n!=c.v", "c.n==c.v and not c.z", "c.n!=c.v or c.z")


class _Writer:
    """Collects the lines of one run. `i` counts instructions, `pc` is the one being written."""

    def __init__(self, start: int):
        self.lines: list[str] = []
        self.i, self.pc, self.next = 0, start, start

    def __call__(self, line: str) -> None:
        self.lines.append(" " + line)

    def leave(self, to: int | str, indent: str = "") -> None:
        self(f"{indent}r[15]={to};c.steps=s+{self.i + 1};h.t=t+{self.i + 1}*k;return")

    def add(self, rd: int | None, a: str, b: str, carry: str, flags: bool) -> None:
        if not flags:
            self(f"r[{rd}]={a}+{b}+{carry}&{M32}")
            return
        self(f"a={a};b={b};x=a+b+{carry};y=x&{M32}")
        self(f"c.n=y>>31==1;c.z=y==0;c.c=x>{M32};c.v=(~(a^b)&(a^y)&2147483648)!=0")
        if rd is not None:
            self(f"r[{rd}]=y")

    def nz(self, rd: int | None, value: str, flags: bool, carry: bool | None = None) -> None:
        self(f"y={value}")
        if flags:
            self("c.n=y>>31==1;c.z=y==0" + ("" if carry is None else f";c.c={carry}"))
        if rd is not None:
            self(f"r[{rd}]=y")

    def memory(self, where: str, size: int, load: int | None, value: str = "", signed: bool = False, after: str = "") -> None:
        """One load (into register `load`) or store. RAM here, everything else through the core."""
        cell = {4: "m4[o>>2]", 2: "m2[o>>1]", 1: "m1[o]"}[size]
        fix = f"(y^{1 << 8 * size - 1})-{1 << 8 * size - 1}&{M32}" if signed else "y"
        self(f"p={where}&{M32};o=p-536870912")
        self(f"if 0<=o<e and not o&{size - 1}:")
        self(f" {'y=' + cell if load is not None else f'{cell}={value}&{(1 << 8 * size) - 1}'}")
        self("else:")
        self(f" r[15]={self.pc};c.steps=s+{self.i + 1};h.t=t+{self.i}*k")
        self(f" y=c.read(p,{size})" if load is not None else f" c.write(p,{size},{value})")
        # a store that isn't to RAM may stop the clock, change the program or wake something, so it ends the run
        self(" if p>=536870912:" if load is not None else " if 1:")
        for line in filter(None, (after, f"r[{load}]={fix}" if load is not None else "")):
            self("  " + line)
        self(f"  r[15]={self.next};h.t+=k;return")
        for line in filter(None, (after, f"r[{load}]={fix}" if load is not None else "")):
            self(line)

    def punt(self, when: str) -> None:
        """Let the core do this one, and end the run."""
        self(f"if {when}:")
        self(f" r[15]={self.pc};c.steps=s+{self.i};h.t=t+{self.i}*k;c.step();h.t+=k;return")

    def many(self, rn: int, regs: list[int], load: bool, down: bool, back: bool) -> bool | None:
        """Several registers to or from RAM. Anything but aligned RAM goes to the core."""
        size = 4 * len(regs)
        if not regs or 13 in regs or rn == 15 or rn in regs and (back or load) or 15 in regs and not load:
            return False
        self(f"p=r[{rn}]{f'-{size}' if down else ''};o=p-536870912")
        bad = f"o<0 or o>e-{size} or o&3"
        if load and 15 in regs:
            self.punt(f"{bad} or m4[(o>>2)+{regs.index(15)}]>>28==15 or not m4[(o>>2)+{regs.index(15)}]&1")
        else:
            self.punt(bad)
        self("o>>=2")
        for i, reg in enumerate(regs):
            self(f"{'x' if reg == 15 else f'r[{reg}]'}=m4[o+{i}]" if load else f"m4[o+{i}]=r[{reg}]")
        if back:
            self(f"r[{rn}]=p{'' if down else f'+{size}'}")
        if 15 in regs:
            self.leave("x&4294967294")
            return None
        return True


def _shifted(rm: int, kind: int, amount: int) -> str | None:
    if kind == 0:
        return f"(r[{rm}]<<{amount}&{M32})" if amount else f"r[{rm}]"
    if kind == 1:
        return f"(r[{rm}]>>{amount})" if amount else "0"
    if kind == 2:
        return f"(((r[{rm}]^2147483648)-2147483648>>{amount or 31})&{M32})"
    return f"((r[{rm}]>>{amount}|r[{rm}]<<{32 - amount})&{M32})" if amount else None


def _data(w: _Writer, kind: int, rn: int, rd: int, b: str, carry: bool | None, s: bool) -> bool:
    if rn == 15 and kind not in (2, 3) or rd == 15 and not (s and kind in (0, 4, 8, 13)):
        return False
    a, to = f"r[{rn}]", None if rd == 15 else rd
    if kind in (0, 1, 2, 3, 4):
        if rn == 15:
            a = "0"
        w.nz(to, {0: f"{a}&{b}", 1: f"{a}&~{b}", 2: f"{a}|{b}", 3: f"{a}|~{b}&{M32}", 4: f"{a}^{b}"}[kind], s, carry)
    elif kind in (8, 10, 11, 13):
        w.add(to, a, b if kind in (8, 10) else f"(~{b}&{M32})", {8: "0", 13: "1"}.get(kind, "c.c"), s)
    elif kind == 14:
        w.add(to, f"(~{a}&{M32})", b, "1", s)
    else:
        return False
    return True


def _narrow(w: _Writer, op: int, literal: Callable[[int], int | None]) -> bool | None:
    """True: go on. None: the run ends here, all written. False: not one of ours."""
    top, rd, rn, rm, imm8, r8 = op >> 11, op & 7, op >> 3 & 7, op >> 6 & 7, op & 0xFF, op >> 8 & 7
    if top < 3:
        amount = op >> 6 & 31
        if top == 0 and not amount:
            w.nz(rd, f"r[{rn}]", True)
            return True
        w(f"a=r[{rn}]")
        w(f"c.c=(a>>{32 - amount if top == 0 else (amount or 32) - 1}&1)==1")
        w.nz(rd, _shifted(rn, top, amount) or "", True)
    elif top == 3:
        b = str(rm) if op >> 10 & 1 else f"r[{rm}]"
        w.add(rd, f"r[{rn}]", f"(~{b}&{M32})" if op >> 9 & 1 else b, str(op >> 9 & 1), True)
    elif top == 4:
        w.nz(r8, str(imm8), True)
    elif top in (5, 7):
        w.add(None if top == 5 else r8, f"r[{r8}]", str(~imm8 & M32), "1", True)
    elif top == 6:
        w.add(r8, f"r[{r8}]", str(imm8), "0", True)
    elif op >> 10 == 0b010000:
        a, b, kind = f"r[{rd}]", f"r[{rn}]", op >> 6 & 15
        logic = {0: f"{a}&{b}", 1: f"{a}^{b}", 8: f"{a}&{b}", 12: f"{a}|{b}", 13: f"{a}*{b}&{M32}", 14: f"{a}&~{b}", 15: f"~{b}&{M32}"}
        if kind in logic:
            w.nz(None if kind == 8 else rd, logic[kind], True)
        elif kind == 9:
            w.add(rd, f"(~{b}&{M32})", "0", "1", True)
        elif kind in (5, 6, 10, 11):
            w.add(rd if kind < 10 else None, a, b if kind in (5, 11) else f"(~{b}&{M32})", {5: "c.c", 6: "c.c", 10: "1", 11: "0"}[kind], True)
        else:
            return False
    elif op >> 10 == 0b010001:
        hd, hm, kind = (op >> 4 & 8) | rd, op >> 3 & 15, op >> 8 & 3
        if kind == 3 and hm != 15 and not rd:
            w(f"x=r[{hm}]")
            w.punt("x>>28==15 or not x&1")
            if op >> 7 & 1:
                w(f"r[14]={w.next | 1}")
            w.leave("x&4294967294")
            return None
        if 15 in (hd, hm) or kind == 3:
            return False
        if kind == 1:
            w.add(None, f"r[{hd}]", f"(~r[{hm}]&{M32})", "1", True)
        else:
            w(f"r[{hd}]=" + (f"r[{hm}]" if kind == 2 else f"r[{hd}]+r[{hm}]&{M32}"))
    elif top == 9:
        word = literal((w.pc + 4 & ~3) + imm8 * 4)
        if word is None:
            return False
        w(f"r[{r8}]={word}")
    elif op >> 12 == 5:
        size, load, signed = ((4, 0, 0), (2, 0, 0), (1, 0, 0), (1, 1, 1), (4, 1, 0), (2, 1, 0), (1, 1, 0), (2, 1, 1))[op >> 9 & 7]
        w.memory(f"r[{rn}]+r[{rm}]", size, rd if load else None, f"r[{rd}]", bool(signed))
    elif op >> 13 == 3 or op >> 12 == 8:
        size = 2 if op >> 12 == 8 else 1 if op >> 12 & 1 else 4
        w.memory(f"r[{rn}]+{(op >> 6 & 31) * size}", size, rd if op >> 11 & 1 else None, f"r[{rd}]")
    elif op >> 12 == 9:
        w.memory(f"r[13]+{imm8 * 4}", 4, r8 if op >> 11 & 1 else None, f"r[{r8}]")
    elif op >> 12 == 10:
        w(f"r[{r8}]=" + (f"r[13]+{imm8 * 4}" if op >> 11 & 1 else str((w.pc + 4 & ~3) + imm8 * 4)))
    elif op >> 8 == 0xB0:
        w(f"r[13]=r[13]{'-' if op >> 7 & 1 else '+'}{(op & 0x7F) * 4}&{M32}")
    elif op & 0xF500 == 0xB100:
        w(f"if r[{rd}]{'!=' if op >> 11 & 1 else '=='}0:")
        w.leave(w.pc + 4 + ((op >> 3 & 0x1F) | (op >> 4 & 0x20)) * 2, " ")
    elif op >> 9 in (0x5A, 0x5E):  # push, pop
        load, regs = op >> 11 & 1, [i for i in range(8) if op >> i & 1]
        return w.many(13, regs + ([15 if load else 14] if op >> 8 & 1 else []), bool(load), not load, True)
    elif op >> 8 == 0xB2:
        w(f"r[{rd}]=" + (f"((r[{rn}]&65535)^32768)-32768&{M32}", f"((r[{rn}]&255)^128)-128&{M32}", f"r[{rn}]&65535",
                         f"r[{rn}]&255")[op >> 6 & 3])
    elif op >> 12 == 13 and op >> 8 & 15 < 14:
        w(f"if {CONDITIONS[op >> 8 & 15]}:")
        w.leave(w.pc + 4 + _sx(imm8, 8) * 2, " ")
    elif top == 0b11100:
        w.leave(w.pc + 4 + _sx(op & 0x7FF, 11) * 2)
        return None
    else:
        return False
    return True


def _wide(core: Core, w: _Writer, h1: int, h2: int, literal: Callable[[int], int | None]) -> bool | None:
    rn, rd, rt, rm, s = h1 & 15, h2 >> 8 & 15, h2 >> 12, h2 & 15, bool(h1 >> 4 & 1)
    if h1 >> 11 == 0b11110 and h2 >> 15:
        sign, j1, j2 = h1 >> 10 & 1, h2 >> 13 & 1, h2 >> 11 & 1
        if h2 >> 12 & 1:
            if h2 >> 14 & 1:
                w(f"r[14]={w.next | 1}")
            w.leave(w.pc + 4 + _sx(sign << 24 | (1 - (j1 ^ sign)) << 23 | (1 - (j2 ^ sign)) << 22
                                   | (h1 & 0x3FF) << 12 | (h2 & 0x7FF) << 1, 25))
            return None
        if h2 >> 14 & 1 or h1 >> 6 & 15 >= 14:
            return False
        w(f"if {CONDITIONS[h1 >> 6 & 15]}:")
        w.leave(w.pc + 4 + _sx(sign << 20 | j2 << 19 | j1 << 18 | (h1 & 0x3F) << 12 | (h2 & 0x7FF) << 1, 21), " ")
        return True
    if h1 >> 11 == 0b11110 and not h1 >> 9 & 1:
        enc, carry = (h1 >> 10 & 1) << 11 | (h2 >> 12 & 7) << 8 | h2 & 0xFF, None
        if enc >> 10 == 0:
            b = enc & 0xFF
            imm = (b, b * 0x00010001, b * 0x01000100, b * 0x01010101)[enc >> 8 & 3]
        else:
            imm = _ror(0x80 | enc & 0x7F, enc >> 7)
            carry = bool(imm >> 31)
        return _data(w, h1 >> 5 & 15, rn, rd, str(imm), carry, s)
    if h1 >> 11 == 0b11110:
        kind, lsb, low = h1 >> 4 & 31, (h2 >> 12 & 7) << 2 | h2 >> 6 & 3, h2 & 31
        imm16 = (h1 & 15) << 12 | (h1 >> 10 & 1) << 11 | (h2 >> 12 & 7) << 8 | h2 & 0xFF
        if rd in (13, 15) or rn == 15 and kind not in (4, 12):
            return False
        if kind in (0, 10):
            w(f"r[{rd}]=r[{rn}]{'-' if kind else '+'}{imm16 & 0xFFF}&{M32}")
        elif kind == 4:
            w(f"r[{rd}]={imm16}")
        elif kind == 12:
            w(f"r[{rd}]=r[{rd}]&65535|{imm16 << 16}")
        elif kind == 28:
            w(f"r[{rd}]=r[{rn}]>>{lsb}&{(1 << low + 1) - 1}")
        elif kind == 20:
            w(f"r[{rd}]=((r[{rn}]>>{lsb}&{(1 << low + 1) - 1})^{1 << low})-{1 << low}&{M32}")
        elif kind in (16, 18, 24, 26) and (lsb or not kind & 2):
            least, most = (0, (1 << low) - 1) if kind & 8 else (-1 << low, (1 << low) - 1)
            w(f"y=({_shifted(rn, kind & 2, lsb)}^2147483648)-2147483648")
            w(f"r[{rd}]={most} if y>{most} else {least & M32} if y<{least} else y&{M32}")
        elif kind == 22 and low >= lsb:
            mask = (1 << low - lsb + 1) - 1 << lsb
            w(f"r[{rd}]=r[{rd}]&{~mask & M32}|r[{rn}]<<{lsb}&{mask}")
        else:
            return False
        return True
    if h1 >> 9 == 0b1110101:
        amount, kind = (h2 >> 12 & 7) << 2 | h2 >> 6 & 3, h2 >> 4 & 3
        logic = h1 >> 5 & 15 < 5
        if rm == 15 or s and logic and (amount or kind):  # these also set the carry
            return False
        b = _shifted(rm, kind, amount)
        return b is not None and _data(w, h1 >> 5 & 15, rn, rd, b, None, s)
    if h1 & 0xFFD0 in (0xE890, 0xE900) and not h2 >> 13 & 1:  # load from here up, store from here down
        load = bool(h1 >> 4 & 1)
        return w.many(rn, [i for i in range(16) if h2 >> i & 1], load, not load, bool(h1 >> 5 & 1))
    if h1 & 0xFF60 == 0xE940 and rn != 15 and 15 not in (rt, rd):  # LDRD, STRD without moving the base
        w(f"p=r[{rn}]{'+' if h1 >> 7 & 1 else '-'}{(h2 & 0xFF) * 4};o=p-536870912")
        w.punt("o<0 or o>e-8 or o&3")
        w("o>>=2")
        w(f"r[{rt}],r[{rd}]=m4[o],m4[o+1]" if s else f"m4[o]=r[{rt}];m4[o+1]=r[{rd}]")
        return True
    if h1 & 0xFFF0 == 0xFB00 and h2 >> 4 & 15 in (0, 1) and 15 not in (rd, rn, rm):
        acc = "0" if rt == 15 else f"r[{rt}]"
        w(f"r[{rd}]={acc}{'-' if h2 >> 4 & 1 else '+'}r[{rn}]*r[{rm}]&{M32}")
        return True
    if h1 & 0xFFF0 == 0xFB10 and not h2 >> 6 & 3 and 15 not in (rd, rn, rm):
        a, b = (f"((r[{reg}]>>{16 * top}&65535^32768)-32768)" for reg, top in ((rn, h2 >> 5 & 1), (rm, h2 >> 4 & 1)))
        w(f"r[{rd}]={'0' if rt == 15 else f'r[{rt}]'}+{a}*{b}&{M32}")
        return True
    if h1 & 0xFF80 == 0xFA00 and h2 >> 12 == 15 and not h2 >> 4 & 15 and not h1 >> 4 & 7 and 15 not in (rd, rn, rm):
        w(f"y=r[{rm}]&255;r[{rd}]=r[{rn}]<<y&{M32}")       # shift left by a register
        return True
    if h1 >> 10 == 0b111011 and h2 >> 9 & 7 == 5 and core.chip.FLOAT and core.chip.regs.get(0xE000ED88, 0) >> 20 & 15 == 15:
        return _float(w, h1, h2)
    if h1 >> 9 == 0b1111100:
        size, load, signed = 1 << (h1 >> 5 & 3), h1 >> 4 & 1, h1 >> 8 & 1
        if size == 8 or signed and not load or rt == 15:
            return False
        after = ""
        if rn == 15:
            word = literal((w.pc + 4 & ~3) + (h2 & 0xFFF) * (1 if h1 >> 7 & 1 else -1)) if size == 4 and load else None
            if word is None:
                return False
            w(f"r[{rt}]={word}")
            return True
        if h1 >> 7 & 1:
            where = f"r[{rn}]+{h2 & 0xFFF}"
        elif h2 >> 11 & 1:
            moved = f"r[{rn}]{'+' if h2 >> 9 & 1 else '-'}{h2 & 0xFF}"
            where = moved if h2 >> 10 & 1 else f"r[{rn}]"
            after = f"r[{rn}]={moved}&{M32}" if h2 >> 8 & 1 else ""
        else:
            where = f"r[{rn}]+(r[{rm}]<<{h2 >> 4 & 3})"
        w.memory(where, size, rt if load else None, f"r[{rt}]", bool(signed), after)
        return True
    return False


def _float(w: _Writer, h1: int, h2: int) -> bool:
    """Loads and stores here; sums are the interpreter's own, without the trip through `step`."""
    pair = h1 & 0xFFE0 == 0xEC40
    if h2 >> 4 & 1 and (h1 >> 8 == 0xEE and h1 != 0xEEF1 or pair) and (h2 >> 12 == 15 or pair and h1 & 15 == 15):
        return False                 # a move to or from the program counter
    w("c.floating=True")
    if h1 >> 9 != 0b1110110 or not h1 & 0x01A0:
        w(f"r[15]={w.pc};c.steps=s+{w.i + 1};c._float({h1},{h2},{w.pc})")    # the place, in case it can't be done
        return True
    d, rn = h2 >> 12 << 1 | h1 >> 6 & 1, h1 & 15
    if h2 >> 8 & 1 or h1 & 0x0120 != 0x0100 or rn == 15:     # double, several at once, or beside the program
        w.punt("1")
        return True
    w(f"p=r[{rn}]{'+' if h1 >> 7 & 1 else '-'}{(h2 & 0xFF) * 4};o=p-536870912")
    w.punt("o<0 or o>e-4 or o&3")
    w(f"c.s[{d}]=m4[o>>2]" if h1 >> 4 & 1 else f"m4[o>>2]=c.s[{d}]")
    return True


def translate(core: Core, start: int) -> Block | None:
    """The run that begins at `start`, or None if its first instruction isn't a common one."""
    flash, base = core.flash, 0x08000000

    def half(at: int) -> int | None:
        return flash[at - base] | flash[at - base + 1] << 8 if core.lowest <= at - base < len(flash) - 1 else None

    def literal(at: int) -> int | None:
        core.translated.add(at >> 11)
        return int.from_bytes(flash[at - base:at - base + 4], "little") if 0 <= at - base <= len(flash) - 4 else None
    w, more = _Writer(start), True
    while w.i < LONGEST:
        op = half(w.pc)
        second = half(w.pc + 2) if op is not None and op >> 11 in (0b11101, 0b11110, 0b11111) else 0
        if op is None or second is None:
            break
        w.next = w.pc + (4 if op >> 11 in (0b11101, 0b11110, 0b11111) else 2)
        kept = len(w.lines)
        more = _wide(core, w, op, second, literal) if w.next == w.pc + 4 else _narrow(w, op, literal)
        if more is False:
            del w.lines[kept:]
            break
        core.translated.update((w.pc >> 11, w.next - 1 >> 11))
        w.i += 1
        if more is None:
            break
        w.pc = w.next
    if not w.i:
        return None
    if more is not None:
        w(f"r[15]={w.pc};c.steps=s+{w.i};h.t=t+{w.i}*k")
    scope: dict = {}
    exec("def run(c,h,r,k,m4,m2,m1,e):\n t=h.t;s=c.steps\n" + "\n".join(w.lines), scope)
    return scope["run"], w.i - 1
