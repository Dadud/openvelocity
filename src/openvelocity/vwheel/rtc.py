"""The chip's slow counter (RTC), run from its internal slow clock, from ST's manual. The stock programs count time with it."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .f103 import Chip

RTC, BDCR = 0x40002800, 0x40021020
SECOND = 10**12


class Rtc:
    """It keeps going through a restart, and stops without power (no battery is modelled)."""

    def __init__(self, chip: Chip):
        self.chip = chip
        self.clear()

    def clear(self) -> None:
        self.control = 0                      # BDCR: clock source and switch
        self.enable, self.flags, self.divider = 0, 0, 0x7FFF
        self.base, self.since = 0, 0

    @property
    def running(self) -> bool:
        return self.control >> 15 & 1 == 1 and self.control >> 8 & 3 == 2

    @property
    def period(self) -> int:
        return (self.divider + 1) * SECOND // self.chip.lsi

    def now(self) -> int:
        passed = (self.chip.t - self.since) // self.period if self.running else 0
        return self.base + passed & 0xFFFFFFFF

    def _settle(self) -> None:
        self.base, self.since = self.now(), self.chip.t

    def load(self, addr: int) -> int | None:
        if addr == BDCR:
            return self.control
        if not RTC <= addr < RTC + 0x28:
            return None
        if addr - RTC in (0x10, 0x14):
            left = self.divider - (self.chip.t - self.since) % self.period * (self.divider + 1) // self.period if self.running else 0
            return left >> (16 if addr - RTC == 0x10 else 0) & 0xFFFF
        now = self.now()
        # writing is always finished and the copy for the program always fresh; the real ones take some slow ticks
        return {0: self.enable, 4: self.flags | 0x28, 0x18: now >> 16, 0x1C: now & 0xFFFF}.get(addr - RTC, 0)

    def store(self, addr: int, value: int) -> bool:
        if addr != BDCR and not RTC <= addr < RTC + 0x28:
            return False
        world, name = self.chip.world, self.chip.name
        if not self.chip.regs.get(0x40007000, 0) >> 8 & 1:
            world.misuse[f"{name}: slow counter written while protected"] += 1
            return True
        self._settle()
        at = addr - RTC
        if addr == BDCR:
            if value >> 16 & 1:
                self.clear()
            else:
                self.control = value
                if value >> 15 & 1 and value >> 8 & 3 != 2:
                    world.lacks(f"{name}: slow counter on another clock than the internal one")
        elif at == 0:
            self.enable = value
            if value:
                world.lacks(f"{name}: slow counter interrupts")
        elif at == 4:
            self.flags = value & 0x10
        elif at in (8, 0xC):
            self.divider = (value & 15) << 16 | self.divider & 0xFFFF if at == 8 else self.divider & 0xF0000 | value & 0xFFFF
        elif at in (0x18, 0x1C):
            self.base = (value & 0xFFFF) << 16 | self.base & 0xFFFF if at == 0x18 else self.base & 0xFFFF0000 | value & 0xFFFF
        else:
            world.lacks(f"{name}: write to {addr:#x}")
        return True
