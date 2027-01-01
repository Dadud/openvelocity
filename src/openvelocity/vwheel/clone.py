"""What the stock programs expect beyond an STM32F103: extra clock and memory settings.

The stock main and panel programs unlock hidden registers, call a routine in the chip's own ROM and
then count time at 216 MHz. The keys, the order and the ROM call are those published for the Air32F103
and MH32F103 (EV-223), which an ST chip doesn't have. We have no copy of that ROM. `rom_call` does
only what its caller needs: set the clock multiplier. Written from public descriptions and behavior.
"""
from __future__ import annotations

import random
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .f103 import Chip

GATE, LOCK, SRAM, QSPI = 0x400210F0, 0x40016C00, 0x40016C18, 0x4002228C
KEYS = (0xA7D93A86, 0xAB12DFCD, 0xCDED3526)
QSPI_KEY = 0xA5A5A5A5
KIND = 0x1FFFF7E8            # its top byte says which ROM the chip has: 26, 27 or 28
KINDS = (26, 27, 28)
ROM_TABLE, SET_CLOCK = 0x1FFFD000, 0x1FFFD100
MULTIPLIER = 0x103C0000      # in the clock register: ST's four bits and one more


def multiplier(cfgr: int) -> int:
    """Up to 16 as on ST's chip. With the extra bit, one more than the number: 0x10280000 is 27."""
    low = cfgr >> 18 & 15
    return low + 17 if cfgr >> 28 & 1 else min(16, low + 2)


class Extras:
    def __init__(self, chip: Chip, kind: int):
        self.chip, self.kind = chip, kind
        self.number = random.Random(f"{chip.world.seed} {chip.name} number").getrandbits(64)
        self.reset()

    def reset(self) -> None:
        self.gate, self.opened, self.qspi = 0, 0, False
        self.sram = 0

    def load(self, addr: int) -> int | None:
        """None: not one of these."""
        if addr == KIND:
            return self.kind << 24
        if addr in (KIND + 4, KIND + 8):   # the rest of the chip's own number, made up
            return self.number >> 8 * (addr - KIND - 4) & 0xFFFFFFFF
        if addr == ROM_TABLE + 12:
            return SET_CLOCK | 1
        if addr in (GATE, LOCK, SRAM):
            return {GATE: self.gate, LOCK: self.opened, SRAM: self.sram}[addr]
        return None

    def store(self, addr: int, value: int) -> bool:
        if addr == GATE:
            self.gate = value & 1
        elif addr == LOCK:
            if not self.gate:
                self.chip.world.misuse[f"{self.chip.name}: extra registers used with their clock off"] += 1
            elif self.opened < 3 and value == KEYS[self.opened]:
                self.opened += 1
            elif value ^ 0xFFFFFFFF in KEYS:
                self.opened = 0
        elif addr == SRAM:
            if self.opened < 3:
                self.chip.world.misuse[f"{self.chip.name}: memory size written while locked"] += 1
            self.sram = value
        elif addr == QSPI:
            self.qspi = value == QSPI_KEY
        else:
            return False
        return True

    def rom_call(self) -> None:
        """(multiplier, flash wait, 0, 1), or for kind 28 (flash wait, 0, 1) once the caller set the multiplier."""
        chip = self.chip
        chip.world.assumed.add("A-39")
        if self.opened < 3 or not self.qspi:
            chip.world.misuse[f"{chip.name}: ROM clock routine called while locked"] += 1
            return
        if self.kind != 28:
            chip.cfgr = chip.cfgr & ~MULTIPLIER | chip.cpu.r[0] & MULTIPLIER
            chip.clock()
