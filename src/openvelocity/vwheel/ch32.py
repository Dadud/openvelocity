"""The rim's chip, a WCH CH32V20x, for running stock's own rim program on the virtual wheel. Simulation only.

As with the base's radio chip (`ch58`), the program's own code runs unchanged and the calls into the maker's closed radio
library are answered here. So the rim reads its simulated pins, paddles and dials, sums up its message and sends it, and
the base's own radio program takes it from there. The rim's own USB plug stays empty.

A register nobody modelled is reported, as on the other chips.
"""
from __future__ import annotations

from ..thumb_sim import SimError
from .ch58 import MCAUSE, MEPC, MSTATUS, MTVEC, Library, RadioChip, StockRadio
from .world import MS, US, World

SECOND = 1_000_000 * US
FLASH, ALIAS, FLASH_SIZE = 0x8000, 0x08000000, 0x78000
RAM, RAM_SIZE, NUMBER = 0x20000000, 0x10000, 0x1FFFF7E8
TIM2, TIM3, TIM4 = 0x40000000, 0x40000400, 0x40000800
GPIO, ADC, DMA, RCC, RTC, TICKS, CONTROL = 0x40010800, 0x40012400, 0x40020000, 0x40021000, 0x40002800, 0xE000F000, 0xE000E000
PAD_LEFT, PAD_RIGHT = 9, 12                               # converter channels (EV-251)
# Set-up registers that only hold what was written. Nothing here follows from a wrong value.
# Backup, power, USB (no cable, so nothing ever happens there), pin options, wake lines, flash waits, the maker's extras
PLAIN = ((0x40005C00, 0x40006400), (0x40006C00, 0x40007400), (0x40010000, 0x40010800), (0x40022000, 0x40022400), (0x40023800, 0x40023C00))


class RimChip(RadioChip):
    """Chip and core in one. The core, its interrupts and the library's task list are the base radio's."""

    def __init__(self, world: World, program: bytes, number: bytes, *, cpi: float = 1.5):
        super().__init__(world, program, cpi=cpi)
        self.name, self.number = "rim", number
        self.library = RimLibrary(self)
        self.pressed: set[tuple[str, int]] = set()             # pins pulled low
        self.pads = {PAD_LEFT: 1000, PAD_RIGHT: 1000}
        self.counts = [0, 0]
        self.lights: list[bytes] = []                          # every set of light pulses sent
        world.every(MS, self._convert)

    def power(self, on: bool = True) -> None:
        self.running, self.epoch = on, self.epoch + 1
        if on:
            self.t = self.world.time
            self.x, self.pc = [0] * 32, FLASH
            self.csrs = {MSTATUS: 0, MTVEC: 0, MEPC: 0, MCAUSE: 0, 0x804: 0, 0xBC0: 0}
            self.ram = bytearray(self.world.rng.randbytes(RAM_SIZE))
            self.regs: dict[int, int] = {}
            self.hz, self.enabled, self.active, self.pending = 8_000_000, 0, [], set()
            self.cost = round(self.cpi * SECOND / self.hz)
            self.priority = bytearray(256)
            self.rang = None
            self.library.reset()
            self.waiting = False

    def lines(self) -> None:
        if self.world.active is not self and self.running:
            self.t = max(self.t, self.world.time)

    # -- memory -----------------------------------------------------------------------------------
    def fetch(self, addr: int) -> int:
        if RAM <= addr < RAM + RAM_SIZE:
            return int.from_bytes(self.ram[addr - RAM:addr - RAM + 2], "little")
        at = addr - FLASH
        if not 0 <= at < len(self.flash) - 1:
            raise SimError(f"rim: runs at {addr:#x}")
        return self.flash[at] | self.flash[at + 1] << 8

    def read(self, addr: int, size: int) -> int:
        if RAM <= addr <= RAM + RAM_SIZE - size:
            return int.from_bytes(self.ram[addr - RAM:addr - RAM + size], "little")
        for start in (FLASH, ALIAS + FLASH):
            if start <= addr < start - FLASH + FLASH_SIZE:
                return int.from_bytes(self.flash[addr - start:addr - start + size].ljust(size, b"\xff"), "little")
        if NUMBER <= addr < NUMBER + 8:
            return int.from_bytes(self.number[addr - NUMBER:addr - NUMBER + size], "little")
        word = self._register(addr & ~3)
        return word >> 8 * (addr & 3) & (1 << 8 * size) - 1

    def _register(self, a: int) -> int:
        value = self.regs.get(a, 0)
        if GPIO <= a < GPIO + 0x1400:
            port, at = "ABCDE"[a - GPIO >> 10], a & 0x3FF
            if at == 8:                                        # what the pins read: pulled up unless pressed
                return 0xFFFF & ~sum(1 << pin for name, pin in self.pressed if name == port)
            return value
        if a in (TIM3 + 0x24, TIM4 + 0x24):
            return self.counts[a == TIM4 + 0x24] % (self.regs.get(a + 8, 0xFFFF) + 1)
        if a == RCC:                                           # each clock is ready as soon as it is switched on
            return value | (value & 0x01010001) << 1
        if a == RCC + 4:
            return value & ~12 | (value & 3) << 2
        if a in (RCC + 0x20, RCC + 0x24):
            return value | (value & 1) << 1
        if a == RTC + 4:
            return value | 0x28                                # the last write is done, the registers are in step
        if a in (RTC + 0x18, RTC + 0x1C):
            return self.world.time * 32768 // SECOND >> (16 if a == RTC + 0x18 else 0) & 0xFFFF
        if a == ADC + 0x4C:
            return 2048                                        # a calibration that finds no error
        if a == TICKS + 4:
            if self.rang is None:
                return 0
            self.t = max(self.t, self.rang)                    # it only waits for this, so skip to it
            return 1
        if (a in self.regs or any(low <= a < high for low, high in PLAIN)
                or any(low <= a < low + 0x400 for low in (TIM2, TIM3, TIM4, ADC, DMA, RCC, RTC, TICKS, CONTROL))):
            return value
        self.world.lacks(f"rim: read {a:#x} at {self.pc:#x}")
        return 0

    def write(self, addr: int, size: int, value: int) -> None:
        if RAM <= addr <= RAM + RAM_SIZE - size:
            self.ram[addr - RAM:addr - RAM + size] = value.to_bytes(size, "little")
            return
        a, shift, mask = addr & ~3, 8 * (addr & 3), (1 << 8 * size) - 1
        value = self.regs.get(a, 0) & ~(mask << shift) | (value & mask) << shift
        was, self.regs[a] = self.regs.get(a, 0), value
        if CONTROL + 0x100 <= a < CONTROL + 0x120:
            self.enabled |= value << 8 * (a - CONTROL - 0x100)
        elif CONTROL + 0x180 <= a < CONTROL + 0x1A0:
            self.enabled &= ~(value << 8 * (a - CONTROL - 0x180))
        elif CONTROL + 0x400 <= addr < CONTROL + 0x500 and size == 1:
            self.priority[addr - CONTROL - 0x400] = value >> shift & 255
        elif a == RCC + 4:
            self._clock(value)
        elif a == ADC + 8:
            self.regs[a] = value & ~12                         # calibration ends at once
        elif a == TICKS:
            self.rang = self.t + self.regs.get(TICKS + 0x10, 0) * (1 if value & 4 else 8) * SECOND // self.hz if value & 1 else None
        elif a == DMA + 0x80 and value & 1 and not was & 1:
            self._light(value)
        elif not (GPIO <= a < GPIO + 0x1400 or any(low <= a < high for low, high in PLAIN)
                  or any(low <= a < low + 0x400 for low in (TIM2, TIM3, TIM4, ADC, DMA, RCC, RTC, TICKS, CONTROL))):
            self.world.lacks(f"rim: write {value:#x} to {addr:#x} at {self.pc:#x}")

    def _clock(self, value: int) -> None:
        if value & 3 == 2:
            times = value >> 18 & 15
            self.hz = 8_000_000 * (18 if times == 15 else times + 2)   # an 8 MHz crystal, undivided
        elif value & 3 == 0:
            self.hz = 8_000_000
        self.cost = round(self.cpi * SECOND / self.hz)

    def _convert(self) -> None:
        """Converter 1 goes round its list of channels for ever, and DMA channel 1 stores what it finds."""
        control, where = self.regs.get(DMA + 8, 0) if self.running else 0, 0
        if not control & 1 or not self.regs.get(ADC + 8, 0) & 1:
            return
        where, count = self.regs.get(DMA + 0x14, 0), self.regs.get(DMA + 0xC, 0)
        channels = [self.regs.get(ADC + 0x34 - 4 * (i // 6), 0) >> 5 * (i % 6) & 31
                    for i in range((self.regs.get(ADC + 0x2C, 0) >> 20 & 15) + 1)]
        for i in range(count):
            self.write(where + 2 * i, 2, self.pads.get(channels[i % len(channels)], 1500))

    def _light(self, control: int) -> None:
        where, count = self.regs.get(DMA + 0x8C, 0), self.regs.get(DMA + 0x84, 0)
        step = 1 << (control >> 10 & 3)
        self.lights.append(bytes(self.read(where + step * i, step) & 255 for i in range(count)))


class RimLibrary(Library):
    """What the rim's program asks of the same library, at this program's addresses."""

    def __init__(self, chip: RimChip):
        super().__init__(chip)
        nothing = lambda *_: 0  # noqa: E731
        self.calls = {
            0xE35C: self.register, 0xE05A: self.set_event, 0xE0B2: self.start_timer, 0xE1B8: self.stop_timer, 0x138D0: self.loop,
            0x135AA: nothing,                                    # no messages between tasks
            0xF95A: self.radio_set, 0xFA62: self.link_send, 0xFCF6: self.link_receive, 0x103B2: self.radio_stop,
            # pairing, set-up, calibration
            0x10706: nothing, 0x10A94: nothing, 0xE398: nothing, 0xE600: nothing, 0x10E0C: nothing, 0xDB88: nothing,
        }

    def reset(self) -> None:
        super().reset()
        self.sent: list[tuple[int, bytes]] = []
        self.failed = 0
        self.base: StockRadio | None = getattr(self, "base", None)

    def stop_timer(self, task: int, event: int, *_: int) -> int:
        self.timers.pop((task, event), None)
        return 0

    def link_receive(self, *_: int) -> int:
        self.listening = True                                    # nobody ever calls the rim first
        return 0

    def link_send(self, buffer: int, length: int, *_: int) -> int:
        chip, base = self.chip, self.base
        data = bytes(chip.read(buffer + i, 1) for i in range(length & 255))
        self.sent.append((chip.world.now, data))
        answer, epoch = None, chip.epoch
        if base and base.rim and base.chip.running and (self.address, self.channel) == (base.chip.library.address, base.chip.library.channel):
            answer = base.chip.library.packet(data)
        self.failed += answer is None

        def news(what: int, packet: bytes = b"") -> None:
            if epoch == chip.epoch:
                self.news.append((what, packet))
                chip.lines()
        # Sent and answered after 0.3 ms, or no answer. The times are guesses
        chip.world.after(300 * US, lambda: news(0x12) if answer is None else news(2, bytes((0xC4, len(answer), *answer))))
        return 0


# Which pin each control pulls low, by the bit it sets in the message (EV-244). Which pads carry them on the board is unseen
PINS = {"4.0": ("C", 10), "4.1": ("C", 11), "4.2": ("B", 14), "4.3": ("B", 15), "4.4": ("C", 6), "4.5": ("C", 12), "4.6": ("B", 13),
        "4.7": ("B", 12), "5.0": ("A", 15), "5.1": ("C", 7), "5.2": ("A", 0), "5.3": ("A", 1), "5.4": ("A", 8), "5.5": ("A", 9),
        "5.6": ("B", 8), "5.7": ("B", 9), "up": ("D", 2), "right": ("B", 5), "down": ("B", 4), "left": ("B", 3)}


class StockRim:
    """Stock's rim program beside the base's own radio program (`ch58.StockRadio`)."""

    NUMBER = bytes(range(0x31, 0x39))                            # a chip number, made up

    def __init__(self, world: World, program: bytes, radio: StockRadio):
        self.chip, self.radio = RimChip(world, program, self.NUMBER), radio
        self.chip.library.base = radio
        radio.own_rim = self
        radio.chip.data_flash[:4] = self.NUMBER[:4]              # paired already, as a wheel is when it is sold

    def press(self, *names: str) -> None:
        self.chip.pressed = {PINS[name] for name in names}

    def turn(self, dial: int, counts: int) -> None:
        """Dial 0 is byte 12 of the message, dial 1 byte 13. How many counts one click has isn't known."""
        self.chip.counts[dial] += counts

    @property
    def sent(self) -> list[tuple[int, bytes]]:
        return self.chip.library.sent
