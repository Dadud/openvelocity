"""The processor around the interpreter: memory, interrupts, two stacks, sleep. From ARM's public
ARMv7-M manual. Interrupts wait for the end of an IT block, a few instructions later than real ones.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from ..thumb_sim import M32, SimError, ThumbSim
from .blocks import Block
from .clone import SET_CLOCK

if TYPE_CHECKING:
    from .f103 import Chip

FLASH_START, FLASH_SIZE, RAM_START = 0x08000000, 0x40000, 0x20000000
NMI, HARD_FAULT, SVC, PENDSV, TICK = 2, 3, 11, 14, 15
CPACR = 0xE000ED88
THREAD = 256   # a priority below every interrupt


class Core(ThumbSim):
    def __init__(self, chip: Chip):
        super().__init__(b"", FLASH_START)
        self.chip, self.flash, self.mem = chip, chip.flash, chip.ram
        self.lowest, self.size = chip.APP - FLASH_START, len(chip.flash)   # where programs may be
        self.unaligned = False      # our programs are built never to need it, stock's aren't
        self.quick = True           # use `blocks`
        whole = memoryview(self.mem)
        self.views = whole.cast("I"), whole.cast("H"), whole, len(whole)
        self.restart()

    def restart(self) -> None:
        self.active: list[int] = []            # exceptions being handled, innermost last
        self.pending: set[int] = set()         # exception numbers: 16 + interrupt number
        self.enabled: set[int] = set()
        self.priority: dict[int, int] = {}
        self.group = 0
        self.primask = self.faultmask = self.basepri = 0
        self.psp, self.other_stack, self.control = 0, 0, 0
        self.next: int | None = None           # what will interrupt before the next instruction
        self.asleep = self.floating = self.back = False
        self.fp_flags = (False,) * 4
        self.taken: dict[int, int] = {}
        self._it = []
        self.forget()

    def forget(self) -> None:
        """The program in flash changed."""
        self.blocks: dict[int, Block | None] = {}
        self.translated: set[int] = set()      # flash pages they came from

    def trace(self, edges: set[tuple[int, int]]) -> None:
        """Note every step taken, as (from, to). For `coverage`."""
        step, r = self.step, self

        def noted() -> None:
            before = r.r[15]
            step()
            edges.add((before, r.r[15]))
        self.step = noted  # type: ignore[method-assign]

    # -- memory -------------------------------------------------------------------------
    def fetch(self, pc: int) -> int:
        at = pc - FLASH_START
        if self.lowest <= at < self.size:
            return self.flash[at] | self.flash[at + 1] << 8
        if pc == SET_CLOCK and self.chip.extras:
            self.chip.extras.rom_call()
            return 0x4770  # bx lr
        raise SimError(f"{self.chip.name}: runs code outside its program, at {pc:#x}")

    def read(self, addr: int, size: int) -> int:
        addr &= M32
        if addr % size and not self.unaligned:
            raise SimError(f"unaligned {size}-byte read at {addr:#x}")
        at = addr - RAM_START
        if 0 <= at <= len(self.mem) - size:
            return int.from_bytes(self.mem[at:at + size], "little")
        at = addr - FLASH_START
        if 0 <= at <= self.size - size:
            return int.from_bytes(self.flash[at:at + size], "little")
        if addr % size:
            raise SimError(f"unaligned access to a peripheral at {addr:#x}")
        if 0x22000000 <= addr < 0x24000000 or 0x42000000 <= addr < 0x44000000:  # one bit per word
            word = addr & 0xF0000000 | (addr & 0x1FFFFFF) >> 5
            return self.read(word & ~3, 4) >> ((word & 3) * 8 + (addr >> 2 & 7)) & 1
        return self.chip.load(addr, size)

    def write(self, addr: int, size: int, value: int) -> None:
        addr &= M32
        if addr % size and not self.unaligned:
            raise SimError(f"unaligned {size}-byte write at {addr:#x}")
        at = addr - RAM_START
        value &= (1 << 8 * size) - 1
        if 0 <= at <= len(self.mem) - size:
            self.mem[at:at + size] = value.to_bytes(size, "little")
        elif addr % size:
            raise SimError(f"unaligned access to a peripheral at {addr:#x}")
        elif 0x22000000 <= addr < 0x24000000 or 0x42000000 <= addr < 0x44000000:
            word = addr & 0xF0000000 | (addr & 0x1FFFFFF) >> 5
            bit = (word & 3) * 8 + (addr >> 2 & 7)
            self.write(word & ~3, 4, self.read(word & ~3, 4) & ~(1 << bit) | (value & 1) << bit)
        else:
            self.chip.store(addr, size, value)

    # -- which interrupt comes next -------------------------------------------------------
    def level(self, number: int) -> int:
        if number in (NMI, HARD_FAULT):
            return number - 4
        return self.priority.get(number, 0) >> self.group + 1

    def current(self) -> int:
        now = min((self.level(n) for n in self.active), default=THREAD)
        if self.basepri:
            now = min(now, self.basepri >> self.group + 1)
        return -1 if self.faultmask else min(now, 0) if self.primask else now

    def decide(self) -> None:
        """Call whenever a request, a mask or a priority may have changed."""
        ready = [n for n in self.pending if n < 16 or n in self.enabled]
        self.next = None
        if ready:
            first = min(ready, key=lambda n: (self.level(n), self.priority.get(n, 0), n))
            self.asleep = False
            if self.level(first) < self.current():
                self.next = first

    def request(self, number: int) -> None:
        self.pending.add(number)
        self.decide()

    # -- entering and leaving ---------------------------------------------------------------
    def interrupt(self) -> None:
        number, r = self.next, self.r
        assert number is not None
        vector = self.read(self.chip.vectors + 4 * number, 4)
        if number == 15 and not vector and self.chip.vectors == FLASH_START:
            # The loader leaves its tick on (EV-152), so it answers it until the program brings its own table.
            self.pending.discard(number)
            self.chip.world.assumed.add("A-20")
            self.chip.t += 30 * self.chip.cost
            self.decide()
            return
        if not vector & 1 or not self.lowest <= vector - FLASH_START < self.size:
            raise SimError(f"{self.chip.name}: exception {number} has no handler ({vector:#x})")
        own = not self.active and self.control >> 1 & 1
        status = (self.n << 31 | self.z << 30 | self.c << 29 | self.v << 28 | 1 << 24
                  | (self.active[-1] if self.active else 0))
        gap, floats = r[13] & 4, self.floating
        if floats:          # the float registers go above the others; the chip may do it lazily, which looks the same
            r[13] -= 72
            gap = r[13] & 4
            for i, value in enumerate((*self.s[:16], self.fp_status(), 0)):
                self.write(r[13] - gap + 4 * i, 4, value)
            self.floating = False
        r[13] -= 32 + gap
        for i, value in enumerate((r[0], r[1], r[2], r[3], r[12], r[14], r[15], status | bool(gap) << 9)):
            self.write(r[13] + 4 * i, 4, value)
        if own:
            self.psp, r[13] = r[13], self.other_stack
        r[14] = (0xFFFFFFF1 if self.active else 0xFFFFFFFD if own else 0xFFFFFFF9) - (16 if floats else 0)
        self.active.append(number)
        self.pending.discard(number)
        self.taken[number] = self.taken.get(number, 0) + 1
        r[15] = vector & ~1
        self.chip.t += 12 * self.chip.cycle
        self.chip.lines()

    def _jump(self, addr: int) -> None:
        if addr >> 28 != 0xF or not self.active:
            super()._jump(addr)
            return
        floats = not addr >> 4 & 1
        addr |= 16
        if floats and not self.chip.FLOAT or addr not in (0xFFFFFFF1, 0xFFFFFFF9, 0xFFFFFFFD) or (addr == 0xFFFFFFF1) != (len(self.active) > 1):
            raise SimError(f"{self.chip.name}: leaves an interrupt with {addr:#x}")
        r = self.r
        self.active.pop()
        self.faultmask = 0
        if addr == 0xFFFFFFFD:
            self.other_stack, r[13] = r[13], self.psp
            self.control |= 2
        elif addr == 0xFFFFFFF9:
            self.control &= ~2
        r[0], r[1], r[2], r[3], r[12], r[14], r[15], status = (self.read(r[13] + 4 * i, 4) for i in range(8))
        r[13] += 32
        if floats:
            *self.s[:16], flags, _ = (self.read(r[13] + 4 * i, 4) for i in range(18))
            self.fp_flags = tuple(bool(flags >> i & 1) for i in (31, 30, 29, 28))
            r[13] += 72
        self.floating = floats
        self.back = self.chip.EAGER and not self.active
        r[13] += 4 if status >> 9 & 1 else 0
        self.n, self.z, self.c, self.v = (bool(status >> i & 1) for i in (31, 30, 29, 28))
        if status & 0x1FF != (self.active[-1] if self.active else 0):
            raise SimError(f"{self.chip.name}: the stack was damaged during an interrupt")
        self.chip.t += 12 * self.chip.cycle
        self.chip.lines()

    # -- the floating-point unit, where the chip has one ------------------------------------------
    def fp_status(self) -> int:
        return sum(bool(flag) << i for flag, i in zip(self.fp_flags, (31, 30, 29, 28)))

    def _float(self, h1: int, h2: int, pc: int) -> None:
        if not self.chip.FLOAT or self.chip.regs.get(CPACR, 0) >> 20 & 15 != 15:
            raise SimError(f"{self.chip.name}: float instruction at {pc:#x} with no unit switched on")
        self.floating = True
        super()._float(h1, h2, pc)

    # -- instructions the plain interpreter leaves out ------------------------------------------
    def _narrow(self, op: int, pc: int, s: bool) -> None:
        if op >> 8 == 0xDF:
            self.pending.add(SVC)
            self.decide()
            if self.next != SVC:
                raise SimError(f"{self.chip.name}: SVC at {pc:#x} can't be taken")
        elif op & 0xFFEC == 0xB660:  # cpsie, cpsid
            on = op >> 4 & 1
            if op & 2:
                self.primask = on
            if op & 1:
                self.faultmask = on
            self.decide()
        elif op in (0xBF20, 0xBF30):  # wfe, wfi
            self.asleep = not (self.pending & self.enabled or any(n < 16 for n in self.pending))
        else:
            super()._narrow(op, pc, s)

    def _wide_branch(self, h1: int, h2: int, pc: int) -> None:
        if h1 & 0xFFE0 == 0xF3E0 and h2 & 0xF000 == 0x8000:
            self.r[h2 >> 8 & 15] = self._special(h2 & 0xFF, pc)
        elif h1 & 0xFFE0 == 0xF380 and h2 & 0xFF00 == 0x8800:
            self._set_special(h2 & 0xFF, self.r[h1 & 15], pc)
        else:
            super()._wide_branch(h1, h2, pc)

    def _special(self, which: int, pc: int) -> int:
        own = not self.active and self.control >> 1 & 1
        if which < 8:
            flags = self.n << 31 | self.z << 30 | self.c << 29 | self.v << 28
            return (flags if not which & 4 else 0) | ((self.active[-1] if self.active else 0) if which & 1 else 0)
        known = {8: self.other_stack if own else self.r[13], 9: self.r[13] if own else self.psp, 16: self.primask,
                 17: self.basepri, 18: self.basepri, 19: self.faultmask, 20: self.control}
        if which not in known:
            raise SimError(f"special register {which} at {pc:#x}")
        return known[which]

    def _set_special(self, which: int, value: int, pc: int) -> None:
        own = not self.active and self.control >> 1 & 1
        if which < 4:
            self.n, self.z, self.c, self.v = (bool(value >> i & 1) for i in (31, 30, 29, 28))
        elif which == 8 and not own or which == 9 and own:
            self.r[13] = value & ~3
        elif which == 8:
            self.other_stack = value & ~3
        elif which == 9:
            self.psp = value & ~3
        elif which == 16:
            self.primask = value & 1
        elif which == 17 or which == 18 and value & 0xF0 and (not self.basepri or value & 0xF0 < self.basepri):
            self.basepri = value & 0xF0
        elif which == 19:
            self.faultmask = value & 1
        elif which == 20:
            if not self.active and (value ^ self.control) & 2:
                if value & 2:
                    self.other_stack, self.r[13] = self.r[13], self.psp
                else:
                    self.psp, self.r[13] = self.r[13], self.other_stack
            self.control = value & 3 if not self.active else self.control & 2 | value & 1
        elif which != 18:
            raise SimError(f"special register {which} at {pc:#x}")
        self.decide()
