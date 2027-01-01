"""Sound going out to and coming in from the headphone chip, as far as the main program notices it.

The stock program lets the headphone chip set the pace and moves samples by DMA round a small buffer. It
is told at every half. We keep that pace, throw the sound away, and hand back silence.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .f103 import Chip

SPI2, SPI3 = 0x40003800, 0x40003C00
RATE = 96_000                              # samples a second: 48,000 for each ear
SECOND = 10**12
PORTS = {(SPI2, 0): 4, (SPI2, 1): 5, (SPI3, 0): 8, (SPI3, 1): 9}   # (port, sends?): DMA channel


class Sound:
    def __init__(self, chip: Chip):
        self.chip = chip
        self.pace = lambda: False          # does the headphone chip give a clock?
        self.reset()

    def reset(self) -> None:
        self.regs = {base + at: 0 for base in (SPI2, SPI3) for at in (0, 4, 0x1C, 0x20)}
        self.started: dict[int, tuple[int, int, int]] = {}   # channel: when, address, length

    def load(self, addr: int) -> int | None:
        return 2 if addr & 0x3FF == 8 else self.regs.get(addr)

    def store(self, addr: int, value: int) -> bool:
        if addr not in self.regs:
            return False
        self.regs[addr] = value
        self.update()
        return True

    def update(self) -> None:
        """Start or stop, after any change to the sound ports or their DMA channels."""
        for (base, sends), n in PORTS.items():
            control, _, peripheral, memory, size = self.chip.dma[n]
            going = (control & 0x21 == 0x21 and control >> 4 & 1 == sends and peripheral == base + 0xC and size > 1
                     and self.regs[base + 0x1C] & 0xC00 == 0xC00 and self.regs[base + 4] >> sends & 1 and self.pace())
            if going and n not in self.started:
                self.started[n] = what = self.chip.t, memory, size
                self._half(n, what, 1)
            elif not going:
                self.started.pop(n, None)

    def _half(self, n: int, what: tuple[int, int, int], count: int) -> None:
        start, memory, size = what
        half = size // 2

        def done() -> None:
            if self.started.get(n) is not what or not self.chip.alive:
                return
            if n in (4, 8):                # silence comes in
                at = memory - 0x20000000 + (count - 1) % 2 * half * 2
                self.chip.ram[at:at + half * 2] = bytes(half * 2)
            self.chip.dma_flag(n, 2 if count % 2 == 0 else 4)
            self._half(n, what, count + 1)
        self.chip.world.at(start + count * half * SECOND // RATE, done)

    def left(self, n: int) -> int | None:
        if n not in self.started:
            return None
        start, _, size = self.started[n]
        return size - (self.chip.t - start) * RATE // SECOND % size
