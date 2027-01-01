"""The chip in the pedals: an STM32F103-like one whose converter fills a buffer by itself, around and around.

Runs stock's pedals program or ours, and stock's own pedals loader if it is given: stock's file carries a whole copy
(EV-261). Simulation only.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from .f103 import ADC, FLASH_START, RAM_START, SECOND, Chip
from .world import MS, World

if TYPE_CHECKING:
    from .parts import Wire

APP, MARK, SAVED = 0x08010000, 0x0800D000, 0x0800A000
CHANNELS = (5, 4, 3)                      # throttle, brake, clutch: pins PA5, PA4, PA3
HALF_CYCLES = (3, 15, 27, 57, 83, 111, 143, 479)     # sample times from the manual, in half clocks
LOADER_IN_STOCK, LOADER_SIZE = 0xA000, 0x6000   # the part stock compares with what is in flash. The file ends before it does


def loader_in(stock: bytes) -> bytes:
    """The loader out of the owner's pedals file."""
    return stock[LOADER_IN_STOCK:].ljust(LOADER_SIZE, b"\xff")


class PedalsChip(Chip):
    def __init__(self, world: World, image: bytes, *, stock_loader: bytes | None = None, clone: int | None = None):
        super().__init__(world, "pedals", image, dirty=False, clone=clone)
        self.stock_loader = stock_loader
        self.whole_start = False                # run that loader, instead of what we know it decides
        self.forced = False                     # the pin that asks for the loader, PB12
        if stock_loader:
            self.flash[:len(stock_loader)] = stock_loader
        self.levels = {channel: 300 for channel in CHANNELS}
        self.analog = lambda channel: self.levels.get(channel, 0)
        self.loader = lambda: self.forced or int.from_bytes(self.flash[MARK - FLASH_START:MARK - FLASH_START + 4], "little") == 1
        self.turn, self.part, self.list, self.running_from = 0, 0, (), -1
        world.every(MS, self._convert)

    def _convert(self) -> None:
        """What the converter put into memory in the last millisecond, one reading after another."""
        if self.state != "app":
            return
        control, _, source, to, size = self.dma[1]
        setting = self.regs.get(ADC + 8, 0)
        if not setting & 1 or not setting >> 22 & 1 and self.running_from < 0:
            self.running_from = -1
            return
        if not (setting >> 1 & 1 and setting >> 8 & 1 and self.regs.get(ADC + 4, 0) >> 8 & 1 and control & 0xFFF == 0x5A1
                and source == ADC + 0x4C and self.clocked(ADC)):
            self.world.lacks(f"{self.name}: converter set up in a way nobody modelled")
            return
        if self.running_from < 0:
            self.running_from, self.turn, self.part = self.epoch, 0, 0
        length = (self.regs.get(ADC + 0x2C, 0) >> 20 & 15) + 1
        channels = [self.regs.get(ADC + 0x34, 0) >> 5 * i & 31 for i in range(length)]
        clock = self.hz // (2 * (self.cfgr >> 14 & 3) + 2)
        self.part += MS
        while True:
            channel = channels[self.turn % length]
            takes = (HALF_CYCLES[self.regs.get(ADC + 0x10, 0) >> 3 * channel & 7] + 25) * SECOND // (2 * clock)
            if self.part < takes:
                return
            self.part -= takes
            at = to - RAM_START + 2 * (self.turn % size)
            self.ram[at:at + 2] = max(0, min(4095, int(self.analog(channel)))).to_bytes(2, "little")
            self.turn += 1

    def adc_write(self, value: int) -> None:
        super().adc_write(value)
        if value >> 22 & 1:                     # the start bit: our millisecond step has to see it
            self.regs[ADC + 8] |= 1 << 22

    def reset(self, cause: str, flags: int) -> None:
        self.running_from = -1
        super().reset(cause, flags)

    def start(self) -> None:
        super().start()
        if self.stock_loader and self.whole_start:       # nothing assumed: the loader itself decides
            self.cpu.lowest = 0
            self.running, self.state = True, "app"
            self.clock()
            self.cpu.r[13], self.cpu.r[15] = self.cpu.read(FLASH_START, 4), self.cpu.read(FLASH_START + 4, 4) & ~1

    def press(self, *levels: float) -> None:
        """Throttle, brake and clutch, as the converter reads them: 0 to 4095."""
        self.levels = {c: int(v) for c, v in zip(CHANNELS, levels)}

    def word(self, at: int) -> int:
        return int.from_bytes(self.flash[at - FLASH_START:at - FLASH_START + 4], "little")
