"""An STM32F103 as our firmware uses it, with time. Written from ST's public manual (RM0008).

Compared with the boards in the older tests: serial bytes take their time on the wire at the
speed the program really set up, flash writes stop the processor, the watchdog and clocks run,
memory starts with rubbish, and a peripheral whose clock is off doesn't answer. A register that
isn't modelled raises `Unmodelled` instead of reading as 0.

Not modelled: interrupts (our firmware uses none; a stock image needs them), exact instruction
timing (`cpi` is an average), bus contention, and electrical behavior.
"""
from __future__ import annotations

from collections.abc import Callable
import random

from ..thumb_sim import SimError, ThumbSim
from .world import MS, US, World

FLASH_START, FLASH_SIZE, APP, PAGE = 0x08000000, 0x40000, 0x08010000, 0x800
RAM_START = 0x20000000
HSI, HSE = 8_000_000, 8_000_000
SECOND = 1_000_000 * US

# Seconds from ST's STM32F103 datasheet, typical values. The real chip may be a clone (A-01).
HSE_START, PLL_LOCK = 2 * MS, 200 * US
PROGRAM, ERASE = 52_500_000, 30 * MS   # one halfword 40-70 us; one page 20-40 ms
LSI_HZ = 40_000                        # 30-60 kHz

RCC, FLASHC, DMA, AFIO, ADC = 0x40021000, 0x40022000, 0x40020000, 0x40010000, 0x40012400
PORTS = {"A": 0x40010800, "B": 0x40010C00, "C": 0x40011000}
TIMERS = {0x40012C00: "TIM1", 0x40000000: "TIM2", 0x40000400: "TIM3"}
USARTS = {0x40013800: "USART1", 0x40004400: "USART2", 0x40004800: "USART3"}
IWDG, BKP, PWR, USB, PMA = 0x40003000, 0x40006C00, 0x40007000, 0x40005C00, 0x40006000
SYSTICK, NVIC, SCB = 0xE000E010, 0xE000E100, 0xE000ED00

# peripheral block: (enable register, bit)
CLOCKED = {DMA: ("AHB", 0), AFIO: ("APB2", 0), PORTS["A"]: ("APB2", 2), PORTS["B"]: ("APB2", 3),
           PORTS["C"]: ("APB2", 4), ADC: ("APB2", 9), 0x40012C00: ("APB2", 11), 0x40013800: ("APB2", 14),
           0x40000000: ("APB1", 0), 0x40000400: ("APB1", 1), 0x40004400: ("APB1", 17),
           0x40004800: ("APB1", 18), USB: ("APB1", 23), PMA: ("APB1", 23), BKP: ("APB1", 27), PWR: ("APB1", 28)}
TX_CHANNEL = {"USART1": 4, "USART2": 7, "USART3": 2}
RX_CHANNEL = {"USART1": 5, "USART2": 6, "USART3": 3}
STORED = {  # registers that only configure things we model elsewhere, or don't affect us
    AFIO: {4}, ADC: {0x10, 0x34}, PWR: {0},
    **{t: {0, 8, 0xC, 0x14, 0x18, 0x1C, 0x20, 0x28, 0x2C, 0x40} for t in TIMERS},
    **{u: {8, 0xC, 0x14} for u in USARTS},
}


class Cpu(ThumbSim):
    """The interpreter on flat memory, with everything else handed to the chip."""

    def __init__(self, chip: Chip):
        super().__init__(b"", FLASH_START)
        self.chip, self.flash, self.mem = chip, chip.flash, chip.ram

    def fetch(self, pc: int) -> int:
        at = pc - FLASH_START
        if not 0x10000 <= at < FLASH_SIZE:
            raise SimError(f"{self.chip.name}: runs code outside its program, at {pc:#x}")
        return self.flash[at] | self.flash[at + 1] << 8

    def read(self, addr: int, size: int) -> int:
        addr &= 0xFFFFFFFF
        if addr % size:
            raise SimError(f"unaligned {size}-byte read at {addr:#x}")
        at = addr - FLASH_START
        if 0 <= at < FLASH_SIZE:
            return int.from_bytes(self.flash[at:at + size], "little")
        at = addr - RAM_START
        if 0 <= at < len(self.mem):
            return int.from_bytes(self.mem[at:at + size], "little")
        return self.chip.load(addr, size)

    def write(self, addr: int, size: int, value: int) -> None:
        addr &= 0xFFFFFFFF
        if addr % size:
            raise SimError(f"unaligned {size}-byte write at {addr:#x}")
        at = addr - RAM_START
        value &= (1 << 8 * size) - 1
        if 0 <= at < len(self.mem):
            self.mem[at:at + size] = value.to_bytes(size, "little")
        else:
            self.chip.store(addr, size, value)


class Usart:
    def __init__(self, chip: Chip, base: int):
        self.chip, self.base, self.name = chip, base, USARTS[base]
        self.sinks: list[Callable[[int, int, int], None]] = []  # (byte, baud, when it ends)
        self.reset()

    def reset(self) -> None:
        self.free = 0                 # when the wire is idle again
        self.data, self.full, self.overrun, self.sr_read = 0, False, False, False

    def reg(self, offset: int) -> int:
        return self.chip.regs.get(self.base + offset, 0)

    @property
    def baud(self) -> int:
        clock = self.chip.hz // (1 if self.name == "USART1" else self.chip.apb1_divider)
        return clock // self.reg(8) if self.reg(8) else 0

    @property
    def byte_time(self) -> int:
        return 10 * SECOND // self.baud

    def on(self, bit: int) -> bool:
        return bool(self.reg(0xC) >> 13 & 1 and self.reg(0xC) >> bit & 1 and self.chip.clocked(self.base))

    def send(self, byte: int, start: int) -> int:
        """Put one byte on the wire at or after `start`. Returns when it has gone."""
        chip = self.chip
        port, pin = {"USART1": ("B", 6) if chip.regs.get(AFIO + 4, 0) >> 2 & 1 else ("A", 9),
                     "USART2": ("A", 2), "USART3": ("B", 10)}[self.name]
        mode = chip.pin_mode(port, pin)
        end = max(start, self.free) + self.byte_time
        self.free = end
        if not self.on(3) or mode & 8 == 0 or mode & 3 == 0:
            chip.world.misuse[f"{chip.name}: {self.name} sends with its transmitter or pin off"] += 1
            return end
        baud = self.baud
        for sink in self.sinks:
            chip.world.at(end, lambda sink=sink: sink(byte, baud, end))
        return end

    def receive(self, byte: int, baud: int, _when: int = 0) -> None:
        """A byte has arrived. A speed more than 3% off reads as rubbish."""
        chip = self.chip
        if not chip.alive or not self.on(2):
            return
        if abs(baud / self.baud - 1) > 0.03:
            chip.world.misuse[f"{chip.name}: {self.name} hears {baud} baud at {self.baud}"] += 1
            byte ^= chip.world.rng.randrange(1, 256)
        channel = RX_CHANNEL[self.name]
        if self.overrun:
            return
        if self.reg(0x14) >> 6 & 1 and chip.dma_ready(channel, self.base + 4):
            chip.dma_take(channel, byte)
        elif self.full:
            self.overrun = True
        else:
            self.data, self.full = byte, True


class Chip:
    def __init__(self, world: World, name: str, image: bytes, *, crystal: bool = True, cpi: float = 1.6,
                 lsi: int = LSI_HZ, ram_size: int = 0x10000, dirty: bool = True):
        self.world, self.name, self.image = world, name, bytes(image)
        self.crystal, self.cpi, self.lsi, self.dirty = crystal, cpi, lsi, dirty
        rng = random.Random(f"{world.seed} {name}")
        self.flash = bytearray(b"\xff" * FLASH_SIZE)
        self.flash[:0x8000] = bytes(0x8000)  # the loader, which we don't have
        self.flash[APP - FLASH_START:APP - FLASH_START + len(image)] = image
        self.ram = bytearray(rng.randbytes(ram_size))
        self.cpu = Cpu(self)
        self.usarts = {base: Usart(self, base) for base in USARTS}
        self.pins: Callable[[str, int], int | None] = lambda port, pin: None  # what drives a pin, if anything
        self.analog: Callable[[int], int] = lambda channel: 0
        self.dials = {base: 0 for base in TIMERS}    # quadrature counts seen by a timer
        self.lights: Callable[[bytes, int], None] = lambda widths, period: None
        self.pin_changed: Callable[[], None] = lambda: None
        self.usb = None
        self.backup = 0
        self.t = self.limit = 0
        self.running = False
        self.state = "off"                      # off, app or loader
        self.resets: list[tuple[int, str]] = []
        self.busy_flash: tuple[int, int, int] | None = None
        self.epoch = 0
        world.chips.append(self)

    # -- power and resets ---------------------------------------------------------------
    def power(self, on: bool = True) -> None:
        if not on:
            if self.running and self.busy_flash and self.busy_flash[0] > self.world.now:
                _, at, size = self.busy_flash
                self.flash[at:at + size] = self.world.rng.randbytes(size)  # cut halfway: could be anything
            self.running, self.state, self.epoch = False, "off", self.epoch + 1
            self.backup = 0
            self.ram[:] = self.world.rng.randbytes(len(self.ram))
            self.pin_changed()
        else:
            self.reset("power", 1 << 27 | 1 << 26)

    def reset(self, cause: str, flags: int) -> None:
        self.resets.append((self.world.time, cause))
        self.epoch += 1
        self.regs: dict[int, int] = {}
        self.enabled = {"AHB": 0x14, "APB1": 0, "APB2": 0}
        self.cfgr, self.cr, self.reset_flags = 0, 1, flags
        self.hse_at = self.pll_at = 0
        self.ports = {p: [0x44444444, 0x44444444, 0] for p in PORTS}  # CRL, CRH, ODR
        self.timers = {t: [0, 0] for t in TIMERS}                     # count and when it was set
        self.dma: dict[int, list[int]] = {n: [0, 0, 0, 0, 0] for n in range(1, 8)}  # CCR CNDTR CPAR CMAR size
        self.sending: dict[int, tuple[int, int, int]] = {}
        self.tick_at, self.tick_seen, self.lost_ticks = 0, 0, 0
        self.watch: list[int] | None = None
        self.unlocked, self.flash_cr, self.flash_ar, self.flash_sr, self.key = False, 0x80, 0, 0, 0
        self.adc_done = self.adc_wait = 0
        self.spin = 0, 0
        self.work_from: int | None = None
        self.worked = self.longest = 0      # time spent busy in the main loop, and the longest pass
        self.busy_flash = None
        for u in self.usarts.values():
            u.reset()
        if self.usb:
            self.usb.reset()
        self.t = max(self.t, self.world.time)
        self.limit = self.t
        self.start()
        self.pin_changed()

    def start(self) -> None:
        """What the loader would do. We only know the pedals chip's loader (A-20)."""
        self.world.assumed.add("A-20")
        stays = self.name == "main" and self.flash[0x39000] == 1
        first = int.from_bytes(self.flash[0x10000:0x10004], "little")
        if stays or first == 0xFFFFFFFF:
            self.running, self.state = False, "loader"
            return
        self.running, self.state = True, "app"
        if self.dirty:  # a loader leaves its own set-up behind
            self.world.assumed.add("A-02")
            self.cr, self.cfgr = 0x03030001 if self.crystal else 0x01000001, 0x001D040A if self.crystal else 0x0038040A
            self.enabled = {"AHB": 0x15, "APB1": 0x00820000, "APB2": 0x400D}
            self.regs[SYSTICK], self.regs[SYSTICK + 4], self.tick_at = 7, 71_999, self.t
            self.dma[5] = [0xA1, 256, 0x40013804, RAM_START + 0x800, 256]
        self.clock()
        cpu = self.cpu
        cpu.r = [self.world.rng.getrandbits(32) for _ in range(13)] + [cpu.read(APP, 4), 0xFFFFFFFF, cpu.read(APP + 4, 4) & ~1]
        cpu._it = []

    @property
    def alive(self) -> bool:
        """Our program is loaded and its peripherals work, even if the program itself is stuck."""
        return self.state == "app"

    def hang(self) -> None:
        """The program stops where it is. Pins, DMA, USB and the watchdog go on."""
        self.running = False

    # -- running ------------------------------------------------------------------------
    def run(self, limit: int) -> None:
        self.limit = limit
        step, writes = self.cpu.step, self.cpu.writes
        epoch = self.epoch
        while self.t < self.limit and self.epoch == epoch:
            step()
            self.t += self.cost
        writes.clear()

    def clock(self) -> None:
        source = self.cfgr & 3
        pll = (HSE if self.cfgr >> 16 & 1 else HSI // 2) * min(16, (self.cfgr >> 18 & 15) + 2)
        self.hz = (HSI, HSE, pll, HSI)[source]
        if self.hz > 72_000_000:
            self.world.misuse[f"{self.name}: runs at {self.hz} Hz, over the chip's limit"] += 1
        self.apb1_divider = 1 if self.cfgr >> 8 & 7 < 4 else 2 << (self.cfgr >> 8 & 3)
        self.cost = round(SECOND * self.cpi / self.hz)

    def clocked(self, block: int) -> bool:
        gate = CLOCKED.get(block)
        return gate is None or bool(self.enabled[gate[0]] >> gate[1] & 1)

    # -- registers ----------------------------------------------------------------------
    @staticmethod
    def block(addr: int) -> int:
        if addr >= 0xE0000000:
            return SYSTICK if addr < 0xE000E020 else NVIC if addr < SCB else SCB
        return addr & ~0x3FF

    def load(self, addr: int, size: int) -> int:
        word, block = addr & ~3, self.block(addr)
        if not self.clocked(block):
            self.world.misuse[f"{self.name}: reads {word:#x} with its clock off"] += 1
            return 0
        value = self.register(block, word - block, word)
        return value >> 8 * (addr & 3) & (1 << 8 * size) - 1

    def register(self, block: int, offset: int, addr: int) -> int:
        t = self.t
        if block == SYSTICK and offset == 0:
            return self.tick()
        for name, base in PORTS.items():
            if block == base:
                if offset == 8:
                    return sum(self.level(name, i) << i for i in range(16))
                if offset in (0, 4, 0xC):
                    return self.ports[name][offset // 4 if offset < 8 else 2]
        if block in TIMERS and offset == 0x24:
            return self.count(block)
        if block == DMA and offset >= 8 and (offset - 8) % 20 < 16 and offset < 8 + 140:
            n, r = divmod(offset - 8, 20)
            return self.remaining(n + 1) if r == 4 else self.dma[n + 1][r // 4]
        if block in USARTS and offset in (0, 4):
            u = self.usarts[block]
            if offset == 0:
                u.sr_read = True
                return u.overrun << 3 | u.full << 5 | (t >= u.free) << 6 | (t >= u.free - u.byte_time if u.baud else 1) << 7
            u.full = False
            if u.sr_read:
                u.overrun = u.sr_read = False
            return u.data
        if block == RCC:
            if offset == 0:
                hse = self.cr >> 16 & 1 and self.crystal and t >= self.hse_at
                pll = self.cr >> 24 & 1 and t >= self.pll_at
                return self.cr & ~0x02020002 | (self.cr & 1) << 1 | bool(hse) << 17 | bool(pll) << 25
            if offset == 4:
                return self.cfgr & ~0xC | (self.cfgr & 3) << 2
            if offset in (8, 0xC, 0x10):
                return 0
            if offset in (0x14, 0x18, 0x1C):
                return self.enabled[("AHB", "APB2", "APB1")[offset // 4 - 5]]
            if offset == 0x24:
                return self.reset_flags
        if block == FLASHC and offset in (0, 0xC, 0x10):
            return {0: self.regs.get(addr, 0x30), 0xC: self.flash_sr, 0x10: self.flash_cr}[offset]
        if block == ADC:
            if offset == 0:
                return (self.adc_done and t >= self.adc_done) << 1
            if offset == 8:
                return self.regs.get(addr, 0) & ~(0xC if t >= self.adc_wait else 0)
            if offset == 0x4C:
                self.adc_done = 0
                return self.analog(self.regs.get(ADC + 0x34, 0) & 31)
        if block == BKP and offset == 4:
            return self.backup
        if block in (USB, PMA) and self.usb:
            return self.usb.load(addr)
        if offset in STORED.get(block, ()) or block == SYSTICK and offset == 4:
            return self.regs.get(addr, 0)
        self.world.lacks(f"{self.name}: read of {addr:#x}")
        return 0

    def store(self, addr: int, size: int, value: int) -> None:
        if FLASH_START <= addr < FLASH_START + FLASH_SIZE:
            return self.program(addr, size, value)
        block, offset = self.block(addr), addr - self.block(addr)
        if size != 4:
            self.world.lacks(f"{self.name}: {size}-byte write to {addr:#x}")
        if not self.clocked(block):
            self.world.misuse[f"{self.name}: writes {addr:#x} with its clock off"] += 1
            return None
        t = self.t
        for name, base in PORTS.items():
            if block == base:
                port = self.ports[name]
                if offset in (0, 4, 0xC):
                    port[offset // 4 if offset < 8 else 2] = value
                elif offset == 0x10:
                    port[2] = port[2] & ~(value >> 16) | value & 0xFFFF
                elif offset == 0x14:
                    port[2] &= ~value
                else:
                    self.world.lacks(f"{self.name}: write to {addr:#x}")
                self.pin_changed()
                return None
        if block == RCC:
            self.rcc(offset, value, addr)
        elif block == FLASHC:
            self.flash_control(offset, value, addr)
        elif block == DMA and offset >= 8 and (offset - 8) % 20 < 16 and offset < 8 + 140:
            n, r = divmod(offset - 8, 20)
            self.dma_write(n + 1, r // 4, value)
        elif block in USARTS and offset == 4:
            u = self.usarts[block]
            if u.free - u.byte_time > t:
                self.world.misuse[f"{self.name}: {u.name} byte written over an unsent one"] += 1
            u.send(value & 0xFF, t)
        elif block in TIMERS and offset == 0x24:
            self.timers[block] = [value, t]
        elif block == ADC and offset == 8:
            self.adc_write(value)
        elif block == IWDG and offset in (0, 4, 8):
            self.watchdog(offset, value)
        elif block == BKP and offset == 4:
            if self.regs.get(PWR, 0) >> 8 & 1:
                self.backup = value & 0xFFFF
            else:
                self.world.misuse[f"{self.name}: backup register written while protected"] += 1
        elif block in (USB, PMA) and self.usb:
            self.usb.store(addr, value)
        elif block == SYSTICK and offset in (0, 4, 8):
            if offset != 8:
                self.regs[addr] = value
            self.tick_at, self.tick_seen = t, 0
        elif block == NVIC:
            pass  # only used to switch interrupts off, and we have none
        elif addr == SCB + 8:
            self.regs[addr] = value
        elif addr == SCB + 0xC:
            if value == 0x05FA0004:
                self.reset("software", 1 << 28 | 1 << 26)
        elif offset in STORED.get(block, ()):
            if block in TIMERS and offset in (0, 0x14, 0x28, 0x2C):
                self.timers[block] = [0 if offset == 0x14 else self.count(block), t]
            self.regs[addr] = value
        else:
            self.world.lacks(f"{self.name}: write to {addr:#x}")
        return None

    def rcc(self, offset: int, value: int, addr: int) -> None:
        if offset == 0:
            if value & ~self.cr & 1 << 16:
                self.hse_at = self.t + HSE_START
            if value & ~self.cr & 1 << 24:
                self.pll_at = self.t + PLL_LOCK
            self.cr = value
        elif offset == 4:
            self.cfgr = value
            want = self.cfgr & 3
            if want == 2 and not (self.cr >> 24 & 1 and self.t >= self.pll_at) or want == 1 and not self.crystal:
                self.world.misuse[f"{self.name}: switches to a clock that isn't running"] += 1
            self.clock()
        elif offset in (0xC, 0x10):
            bus = "APB2" if offset == 0xC else "APB1"
            for block, (where, bit) in CLOCKED.items():
                if where == bus and value >> bit & 1:
                    self.clear(block)
        elif offset in (0x14, 0x18, 0x1C):
            self.enabled[("AHB", "APB2", "APB1")[offset // 4 - 5]] = value
        elif offset == 0x24:
            if value >> 24 & 1:
                self.reset_flags = 0
        elif offset != 8:
            self.world.lacks(f"{self.name}: write to {addr:#x}")

    def clear(self, block: int) -> None:
        for addr in [a for a in self.regs if self.block(a) == block]:
            del self.regs[addr]
        for name, base in PORTS.items():
            if base == block:
                self.ports[name] = [0x44444444, 0x44444444, 0]
        if block in TIMERS:
            self.timers[block] = [0, self.t]
        if block in USARTS:
            self.usarts[block].reset()
        if block == USB and self.usb:
            self.usb.reset()

    # -- pins ---------------------------------------------------------------------------
    def pin_mode(self, port: str, pin: int) -> int:
        return self.ports[port][pin // 8] >> 4 * (pin % 8) & 15

    def level(self, port: str, pin: int) -> int:
        mode, latch = self.pin_mode(port, pin), self.ports[port][2] >> pin & 1
        if mode & 3 and not mode & 8:
            return latch
        driven = self.pins(port, pin)
        if driven is not None:
            return driven
        return latch if mode == 8 else 0

    def output(self, port: str, pin: int) -> int | None:
        """What the chip drives, or None if it leaves the pin alone. Pulls count: they light the power light."""
        mode = self.pin_mode(port, pin)
        return self.ports[port][2] >> pin & 1 if mode & 3 and not mode & 8 or mode == 8 else None

    # -- time ---------------------------------------------------------------------------
    def tick(self) -> int:
        """Reading the millisecond flag clears it. Finding it clear is the main loop waiting."""
        control = self.regs.get(SYSTICK, 0)
        if not control & 1:
            return control
        period = (self.regs.get(SYSTICK + 4, 0) + 1) * SECOND // self.hz
        passed = (self.t - self.tick_at) // period
        if passed > self.tick_seen:
            self.lost_ticks += passed - self.tick_seen - 1
            self.tick_seen = passed
            self.work_from = self.t
            return control | 1 << 16
        if self.work_from is not None:
            self.longest = max(self.longest, self.t - self.work_from)
            self.worked += self.t - self.work_from
            self.work_from = None
        # Sleeping past the next event is fine: everything that happens meanwhile is there on waking.
        self.t = min(self.t + self.world.quantum, max(self.t, self.tick_at + (passed + 1) * period))
        return control

    def count(self, timer: int) -> int:
        value, since = self.timers[timer]
        top = self.regs.get(timer + 0x2C, 0xFFFF) + 1
        if self.regs.get(timer + 8, 0) & 7 == 3:
            return (value + self.dials[timer]) % top
        if self.regs.get(timer, 0) & 1:
            value += (self.t - since) * (self.hz // (self.regs.get(timer + 0x28, 0) + 1)) // SECOND
            here = self.cpu.r[15]
            if here == self.spin[0] and self.t - self.spin[1] < US:  # a wait loop: skip ahead a little
                self.t += self.world.quantum // 4
            self.spin = here, self.t
        return value % top

    def watchdog(self, offset: int, value: int) -> None:
        if offset:
            self.regs[IWDG + offset] = value
        elif value == 0xAAAA and self.watch:
            self.watch[0] = self.t
        elif value == 0xCCCC and not self.watch:
            self.watch = [self.t]
            self._watch(self.epoch)

    def _watch(self, epoch: int) -> None:
        if self.epoch != epoch or not self.watch:
            return
        ticks = (self.regs.get(IWDG + 8, 0xFFF) + 1) * (4 << self.regs.get(IWDG + 4, 0))
        due = self.watch[0] + ticks * SECOND // self.lsi
        if due <= self.world.time:
            self.reset("watchdog", 1 << 29 | 1 << 26)
        else:
            self.world.at(due, lambda: self._watch(epoch))

    # -- DMA ----------------------------------------------------------------------------
    def dma_write(self, n: int, r: int, value: int) -> None:
        channel = self.dma[n]
        if channel[0] & 1 and r != 0:
            self.world.misuse[f"{self.name}: DMA channel {n} changed while running"] += 1
            return
        if r == 1:
            channel[4] = value
        if r == 0 and channel[0] & 1 and not value & 1:
            channel[1] = self.remaining(n)
            self.sending.pop(n, None)
        started = r == 0 and value & 1 and not channel[0] & 1
        channel[r] = value
        if started and value >> 4 & 1:
            self.dma_send(n, channel[2], channel[3], channel[1])

    def dma_send(self, n: int, to: int, source: int, count: int) -> None:
        data = bytes(self.ram[source - RAM_START:source - RAM_START + count])
        for u in self.usarts.values():
            if to == u.base + 4 and TX_CHANNEL[u.name] == n:
                if not u.reg(0x14) >> 7 & 1 or not u.baud:
                    self.world.misuse[f"{self.name}: DMA to {u.name}, which doesn't ask for it"] += 1
                    return
                start = max(self.t, u.free)
                self.sending[n] = (start, u.byte_time, count)
                for byte in data:
                    u.send(byte, start)
                return
        if to == 0x40000440 and n == 3 and self.regs.get(0x4000040C, 0) >> 8 & 1:
            period = (self.regs.get(0x4000042C, 0) + 1) * SECOND // self.hz
            self.sending[n] = (self.t, period, count)
            self.world.after(count * period, lambda: self.lights(data, period))
            return
        self.world.lacks(f"{self.name}: DMA channel {n} to {to:#x}")

    def remaining(self, n: int) -> int:
        """Bytes the DMA hasn't handed over yet. The last one is still on the wire when this is 0."""
        if n not in self.sending:
            return self.dma[n][1]
        start, each, count = self.sending[n]
        return max(0, count - 1 - (self.t - start) // each) if self.t >= start else count

    def dma_ready(self, n: int, source: int) -> bool:
        control, left, peripheral, *_ = self.dma[n]
        return bool(control & 1 and not control >> 4 & 1 and left and peripheral == source and self.clocked(DMA))

    def dma_take(self, n: int, byte: int) -> None:
        channel = self.dma[n]
        self.ram[channel[3] - RAM_START + channel[4] - channel[1]] = byte
        channel[1] -= 1
        if not channel[1] and channel[0] >> 5 & 1:
            channel[1] = channel[4]

    # -- analog -------------------------------------------------------------------------
    def adc_write(self, value: int) -> None:
        clock = self.hz // (2 * (self.cfgr >> 14 & 3) + 2)
        if clock > 14_000_000:
            self.world.misuse[f"{self.name}: converter clocked at {clock} Hz"] += 1
        if value & 0xC:
            self.adc_wait = self.t + 100 * SECOND // clock
        if value >> 22 & 1:
            self.adc_done = self.t + 252 * SECOND // clock
        self.regs[ADC + 8] = value & ~(1 << 22)

    # -- flash --------------------------------------------------------------------------
    def flash_control(self, offset: int, value: int, addr: int) -> None:
        if offset == 0:
            self.regs[addr] = value
        elif offset == 4:
            right = (0x45670123, 0xCDEF89AB)[min(self.key, 1)]
            self.key = self.key + 1 if value == right and self.key < 2 else 9
            self.unlocked = self.key == 2
        elif offset == 0x14:
            self.flash_ar = value
        elif offset == 0x10:
            if value & 0x80:
                self.unlocked, self.key, self.flash_cr = False, 0, 0x80
            elif not self.unlocked:
                self.world.misuse[f"{self.name}: flash control written while locked"] += 1
            else:
                self.flash_cr = value
                if value & 0x42 == 0x42:
                    at = (self.flash_ar - FLASH_START) & ~(PAGE - 1)
                    self.flash_busy(at, PAGE, ERASE, b"\xff" * PAGE)
        else:
            self.world.lacks(f"{self.name}: write to {addr:#x}")

    def program(self, addr: int, size: int, value: int) -> None:
        at = addr - FLASH_START
        if size != 2 or not self.unlocked or not self.flash_cr & 1 or self.flash[at:at + 2] != b"\xff\xff":
            self.world.misuse[f"{self.name}: flash write the chip would refuse"] += 1
            return
        self.flash_busy(at, 2, PROGRAM, value.to_bytes(2, "little"))

    def flash_busy(self, at: int, size: int, duration: int, result: bytes) -> None:
        """The processor stops, because it runs from the same flash. Serial DMA goes on."""
        if not self.cr & 1:
            self.world.misuse[f"{self.name}: flash written without the internal clock"] += 1
        self.t += duration
        self.busy_flash = (self.t, at, size)
        self.flash[at:at + size] = result
