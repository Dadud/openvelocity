"""The rim's chip, a WCH CH32V20x, for running stock's own rim program on the virtual wheel. Simulation only.

As with the base's radio chip (`ch58`), the program's own code runs unchanged and the calls into the maker's closed radio
library are answered here. Our own program (`openfw/rim`) talks to the radio's registers instead (`air.RimAir`). So the
rim reads its simulated pins, paddles and dials, sums up its message and sends it, and the base's radio program takes it
from there. A computer on the rim's own USB plug is `usb.Computer`, as on the base.

A register nobody modelled is reported, as on the other chips.
"""
from __future__ import annotations

from typing import Any

from ..thumb_sim import SimError
from .air import RimAir
from .ch58 import MCAUSE, MEPC, MSTATUS, MTVEC, Library, RadioChip, StockRadio
from .world import MS, US, World

SECOND = 1_000_000 * US
FLASH, ALIAS, FLASH_SIZE = 0x8000, 0x08000000, 0x78000
RAM, RAM_SIZE, NUMBER = 0x20000000, 0x10000, 0x1FFFF7E8
TIM2, TIM3, TIM4 = 0x40000000, 0x40000400, 0x40000800
GPIO, ADC, DMA, RCC, RTC, TICKS, CONTROL = 0x40010800, 0x40012400, 0x40020000, 0x40021000, 0x40002800, 0xE000F000, 0xE000E000
USB, PMA, EXTRAS, DOG, FLASH_PART = 0x40005C00, 0x40006000, 0x40023800, 0x40003000, 0x40022000
AIR, CORE_RESET, TICK, USB_LINE = RimAir.BASE, 0xE000E048, 12, 36
TRIAL_PAGE = 0x0801F700                                     # ours: has a computer reached this program yet?
MARK_PAGE, MARK = 0x0801F800, 0x12345678                  # what asks the loader to stay (EV-251)
KEYS = [(4, 0x45670123), (4, 0xCDEF89AB), (0x24, 0x45670123), (0x24, 0xCDEF89AB)]
PAD_LEFT, PAD_RIGHT = 9, 12                               # converter channels (EV-251)
# Set-up registers that only hold what was written. Nothing here follows from a wrong value.
# Backup, power, USB (used while no computer is there, so nothing ever happens), pin options, wake lines, flash waits, the maker's extras
PLAIN = ((0x40005C00, 0x40006400), (0x40006C00, 0x40007400), (0x40010000, 0x40010800), (0x40022000, 0x40022400), (0x40023800, 0x40023C00))


class RimChip(RadioChip):
    """Chip and core in one. The core, its interrupts and the library's task list are the base radio's."""

    def __init__(self, world: World, program: bytes, number: bytes, *, cpi: float = 1.5, own: bool = False):
        super().__init__(world, program, cpi=cpi)
        self.name, self.number = "rim", number
        self.library: Any = RimAir(self) if own else RimLibrary(self)
        self.pressed: set[tuple[str, int]] = set()             # pins pulled low
        self.pads = {PAD_LEFT: 1000, PAD_RIGHT: 1000}
        self.counts = [0, 0]
        self.lights: list[bytes] = []                          # every set of light pulses sent
        self.usb = None                                        # `usb.Block`, once a computer is plugged in
        self.pages: dict[int, bytes] = {}                      # written by the program itself. They stay when the power goes
        self.filling: tuple[int, bytearray] = (0, bytearray())
        self.reasons = 0                                       # why it last started: bits 28 itself, 29 watchdog
        world.every(MS, self._convert)

    @property
    def mark_page(self) -> bytes | None:
        return self.pages.get(MARK_PAGE)

    def restart(self, why: str) -> None:
        self.reasons |= 1 << (29 if why == "watchdog" else 28)
        before = self.reasons
        super().restart(why)
        self.reasons = before

    def power(self, on: bool = True) -> None:
        self.reasons = 0
        # With the mark there, the loader stays and no program runs (EV-251: inferred, the loader was never seen).
        on = on and (self.mark_page or b"")[:4] != MARK.to_bytes(4, "little")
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
            self.rang, self.keys = None, []
            self.watched, self.fed = False, 0
            if self.usb:
                self.usb.reset()
            self.library.reset()
            self.waiting = False

    alive = property(lambda self: self.running)

    def clocked(self, _: int) -> bool:
        return bool(self.regs.get(RCC + 0x1C, 0) >> 23 & 1)

    def patience(self) -> int:
        """Its watchdog counts a clock of about 40 kHz."""
        return (self.regs.get(DOG + 8, 0xFFF) + 1) * (4 << self.regs.get(DOG + 4, 0)) * SECOND // 40_000

    def lines(self) -> None:
        if self.usb:
            (self.pending.add if self.usb.wants() else self.pending.discard)(USB_LINE)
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
        if addr & ~255 in self.pages:
            return int.from_bytes(self.pages[addr & ~255][addr & 255:][:size], "little")
        for start in (FLASH, ALIAS + FLASH):
            if start <= addr < start - FLASH + FLASH_SIZE:
                return int.from_bytes(self.flash[addr - start:addr - start + size].ljust(size, b"\xff"), "little")
        if NUMBER <= addr < NUMBER + 8:
            return int.from_bytes(self.number[addr - NUMBER:addr - NUMBER + size], "little")
        word = self._register(addr & ~3)
        return word >> 8 * (addr & 3) & (1 << 8 * size) - 1

    def _register(self, a: int) -> int:
        value = self.regs.get(a, 0)
        if AIR <= a < AIR + 0x2000 and isinstance(self.library, RimAir):
            return self.library.load(a - AIR)
        if self.usb and USB <= a < PMA + 0x400:
            return self.usb.load(a)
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
            return value | (value & 1) << 1 | (self.reasons if a == RCC + 0x24 else 0)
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
        if AIR <= a < AIR + 0x2000 and isinstance(self.library, RimAir):
            self.library.store(a - AIR, value)
            return
        if self.usb and USB <= a < PMA + 0x400:
            self.usb.store(a, value)
            self.lines()
            return
        if FLASH_PART <= a < FLASH_PART + 0x28 or TRIAL_PAGE <= a < MARK_PAGE + 256:
            self._flash(a, value)
            return
        value = self.regs.get(a, 0) & ~(mask << shift) | (value & mask) << shift
        was, self.regs[a] = self.regs.get(a, 0), value
        if CONTROL + 0x100 <= a < CONTROL + 0x120:
            self.enabled |= value << 8 * (a - CONTROL - 0x100)
        elif CONTROL + 0x180 <= a < CONTROL + 0x1A0:
            self.enabled &= ~(value << 8 * (a - CONTROL - 0x180))
        elif CONTROL + 0x400 <= addr < CONTROL + 0x500 and size == 1:
            self.priority[addr - CONTROL - 0x400] = value >> shift & 255
        elif a == RCC + 0x24 and value >> 24 & 1:
            self.reasons, self.regs[a] = 0, value & 1
        elif a == RCC + 4:
            self._clock(value)
        elif a == ADC + 8:
            self.regs[a] = value & ~12                         # calibration ends at once
        elif a == TICKS:
            self.rang = self.t + self.regs.get(TICKS + 0x10, 0) * (1 if value & 4 else 8) * SECOND // self.hz if value & 1 else None
            self.epoch_ticks = epoch = (self.epoch, self.t)
            if value & 11 == 11:                               # interrupts, and starts over by itself
                self._tick(epoch, self.rang)
        elif a == TICKS + 4 and not value & 1:
            self.pending.discard(TICK)
        elif a == EXTRAS and self.usb:
            self.usb.pull = value >> 1 & 1
        elif a == DOG and value in (0xAAAA, 0xCCCC):
            self.fed, self.watched = self.t, self.watched or value == 0xCCCC
        elif a == DOG or DOG < a <= DOG + 8:
            pass
        elif a == CORE_RESET and value == 0xBEEF0080:
            self.world.after(1 * US, lambda epoch=self.epoch: self.restart("itself") if epoch == self.epoch else None)
        elif a == DMA + 0x80 and value & 1 and not was & 1:
            self._light(value)
        elif not (GPIO <= a < GPIO + 0x1400 or any(low <= a < high for low, high in PLAIN)
                  or any(low <= a < low + 0x400 for low in (TIM2, TIM3, TIM4, ADC, DMA, RCC, RTC, TICKS, CONTROL))):
            self.world.lacks(f"rim: write {value:#x} to {addr:#x} at {self.pc:#x}")

    def _tick(self, epoch: tuple[int, int], when: int) -> None:
        def ring() -> None:
            if epoch == self.epoch_ticks and self.running and epoch[0] == self.epoch:
                self.pending.add(TICK)
                self.lines()
                self._tick(epoch, when + (self.regs[TICKS + 0x10] + 1) * (1 if self.regs[TICKS] & 4 else 8) * SECOND // self.hz)
        self.world.at(when, ring)

    def _flash(self, a: int, value: int) -> None:
        """Only what the programs do with it: erase and fill the page with the mark, or the one before it."""
        if a < FLASH_PART:
            if self.keys != KEYS or not self.regs.get(FLASH_PART + 0x10, 0) >> 16 & 1:
                self.world.misuse["rim: writes flash without unlocking it"] += 1
            else:
                self.filling[1][a & 255:(a & 255) + 4] = value.to_bytes(4, "little")
                if a & ~255 != self.filling[0]:
                    self.world.misuse["rim: fills another page than it erased"] += 1
            return
        at, was = a - FLASH_PART, self.regs.get(a, 0)
        self.regs[a] = value
        if at in (4, 0x24):
            self.keys = [*self.keys, (at, value)][-4:]
            if self.keys == KEYS:                              # the keys clear both locks, as the chip's manual says
                self.regs[FLASH_PART + 0x10] = self.regs.get(FLASH_PART + 0x10, 0) & ~0x8080
        elif at == 0x10 and self.keys == KEYS and value & ~was & 0x200040:
            if value & 0x40 and not (value >> 17 & 1 and self.regs.get(FLASH_PART + 0x14) in (MARK_PAGE, TRIAL_PAGE)):
                self.world.misuse["rim: erases flash outside its two pages"] += 1
            elif value & 0x40:
                self.filling = (self.regs[FLASH_PART + 0x14], bytearray(b"\xff" * 256))
                self.pages[self.filling[0]] = bytes(self.filling[1])
            else:
                self.pages[self.filling[0]] = bytes(self.filling[1])
        if at == 0x10:
            self.regs[a] &= ~0x200040                          # done at once
            if value & 0x8080:
                self.keys = []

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
    """Stock's rim program, or ours, beside a radio program in the base (`ch58.StockRadio`)."""

    NUMBER = bytes(range(0x31, 0x39))                            # a chip number, made up

    def __init__(self, world: World, program: bytes, radio: StockRadio, own: bool = False):
        self.chip, self.radio = RimChip(world, program, self.NUMBER, own=own), radio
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
