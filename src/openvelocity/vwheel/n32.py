"""The motor chip, a Nations N32G455 (inferred, EV-158), so that stock's own motor program can run.

It is an STM32F103 in most ways, so this builds on `f103` and adds what differs: a faster processor with a
floating-point unit, 32-bit flash writes, port 6, the SPI position sensor, and the three things that close
the loop with a motor: PWM on timer 1, the current converters it triggers, and the supply reading.
Registers are as the stock program uses them, checked against the maker's public N32G45x manual where that is named.
Simulation only. No device access.

Not modelled, and reported if the program depends on them: the second motor (timer 8), the amplifiers' gain
and the comparators that could cut the PWM. They are set up by the program and never trip here (A-52).
"""
from __future__ import annotations

from collections.abc import Callable
import math
import struct

from ..thumb_sim import SimError
from . import f103
from .core import CPACR, FLASH_START, RAM_START
from .f103 import ADC, AFIO, DMA, DMA2, FLASHC, PWR, RCC, SECOND, SPI2, Chip, Usart
from .parts import Port, Wire
from .physics import ThreePhase
from .world import US, World

MAIN_LINK, LINK4, LINK5 = 0x40015000, 0x40004C00, 0x40005000
TIM1, TIM4, TIM8 = 0x40012C00, 0x40000800, 0x40013400
ADCS = {0x40020800: 1, 0x40020C00: 2, 0x40021800: 3, 0x40021C00: 4}
AMPLIFIERS, COMPARATORS, REFERENCE = 0x40002000, 0x40002400, 0x40001800
CRYSTAL = 8_000_000
DEBUG = 0xE0042004                      # keeps timers still for a debugger; does nothing here
WORD = 100 * US                         # one 32-bit flash write; guess, as for the F103
CURRENT, BRAKE, UPDATE = 18, 0x40000838, 25
CENTER, START_ANGLE = 0x4E000, 0x4F000  # in flash: saved by the program itself
CALIBRATED = 0x11FF7448                # marks a saved start angle
PANEL_PORT = LINK5                     # the program never switches port 4 on by itself
ASKED = 0x20001C3C + 0x14E              # the program's asked-for current, FULL at most
FULL = 7600                             # set by the program itself at start-up (EV-241)
OUTPUTS = 0x555                         # timer 1: all six gate signals on

TIMERS = f103.TIMERS
USARTS = {LINK4: "UART4", LINK5: "UART5", MAIN_LINK: "UART6"}
PORTS = {**f103.PORTS, "E": 0x40011800, "F": 0x40011C00, "G": 0x40012000}


class Sensor:
    """A magnetic angle sensor on SPI2. Sends 14 angle bits from the first clock, then 10 we leave at 0.

    The stock program keeps the first 14 bits of the three bytes it gets and ignores the fourth.
    """

    def __init__(self, angle: Callable[[], int]):
        self.angle, self.selected, self.bytes = angle, False, b""
        self.stuck: int | None = None       # a reading it repeats for ever
        self.silent = False                 # the line stays low

    def select(self, on: bool) -> None:
        if on and not self.selected:
            value = self.angle() if self.stuck is None else self.stuck
            self.bytes = (0 if self.silent else (value & 0x3FFF) << 10).to_bytes(3, "big")
        self.selected = on

    def exchange(self, byte: int) -> int:
        if not self.selected or not self.bytes:
            return 0
        out, self.bytes = self.bytes[0], self.bytes[1:]
        return out


class MotorProcessor(Chip):
    FLASH_SIZE, APP, LOADER, FASTEST = 0x80000, 0x08006000, 0x6000, 144_000_000
    PORTS, LINES, TIMERS, USARTS = PORTS, "ABCDEFG", TIMERS, USARTS
    CLOCKED = {**{k: v for k, v in f103.CLOCKED.items() if k < 0x40005C00 or k >= 0x40006C00 and k != ADC},
               PORTS["E"]: ("APB2", 6), PORTS["F"]: ("APB2", 7), PORTS["G"]: ("APB2", 8),
               **{base: ("AHB", 11 + n) for base, n in ADCS.items()}, LINK5: ("APB1", 20), MAIN_LINK: ("APB2", 17),
               AMPLIFIERS: ("APB1", 31), COMPARATORS: ("APB1", 6)}
    STORED = {AFIO: set(range(4, 0x40, 4)), PWR: {0, 4, 8, 0xC, 0x10},
              **{t: f103.STORED[t] | {0x48, 0x54, 0x58, 0x5C} for t in TIMERS},
              **{u: {8, 0xC, 0x10, 0x14} for u in USARTS},
              **{a: {4, 8, *range(0xC, 0x3C, 4), 0x50, 0x54, 0x5C, 0x60} for a in ADCS},
              REFERENCE: {0x20}, AMPLIFIERS: set(range(0, 0x400, 4)), COMPARATORS: set(range(0, 0x400, 4)), SPI2: {0, 4, 0x10, 0x1C, 0x20}}
    DMAS = {n: 10 + n if n < 8 else 66 if n == 8 else 47 + n if n < 13 else 50 + n for n in range(1, 17)}
    SPLIT = 8
    TX_CHANNEL, RX_CHANNEL = {"UART4": 13, "UART5": 1, "UART6": 10}, {"UART4": 11, "UART5": 8, "UART6": 9}
    INTERRUPT = {**f103.INTERRUPT, "UART4": 52, "UART5": 53, "UART6": 74}
    LIGHTS: dict = {}
    FAST_USARTS = {"UART6"}
    FLOAT = EAGER = True

    def __init__(self, world: World, program: bytes, **settings):
        self.sensor = Sensor(lambda: 0)
        self.currents: Callable[[], tuple[int, int, int]] = lambda: (2048, 2048, 0)   # two phases and the supply
        self.pwm: Callable[[int, tuple[float, float, float] | None], None] = lambda length, duties: None
        self.temperature: Callable[[], int] = lambda: 3000
        super().__init__(world, "motor", program, **{"cpi": 1.3, "ram_size": 0x24000, "dirty": False, **settings})
        self.cpu.unaligned = self.skip = True
        self.worst = 0              # longest time from the converters' request to the end of its interrupt

    def reset(self, cause: str, flags: int) -> None:
        self.adc = {base: [0, 0, 0] for base in ADCS}    # flags, two held readings
        self.spi, self.spi_free, self.turning = 0, 0, False
        super().reset(cause, flags)
        self.enabled = {"AHB": 0x14, "APB1": 0, "APB2": 0}

    # -- clocks ---------------------------------------------------------------------------------
    def clock(self) -> None:
        source, n = self.cfgr & 3, self.cfgr >> 18 & 15 | (self.cfgr >> 27 & 1) << 4
        times = n + 2 if n < 15 else 16 if n == 15 else n + 1
        base = CRYSTAL // (1 + (self.cfgr >> 17 & 1)) if self.cfgr >> 16 & 1 else 4_000_000
        self.hz = (8_000_000, CRYSTAL, base * times, 8_000_000)[source]
        if self.hz > self.FASTEST:
            self.world.misuse[f"{self.name}: runs at {self.hz} Hz, over the chip's limit"] += 1
        self.apb1_divider = 1 if self.cfgr >> 8 & 7 < 4 else 2 << (self.cfgr >> 8 & 3)
        self.apb2_divider = 1 if self.cfgr >> 11 & 7 < 4 else 2 << (self.cfgr >> 11 & 3)
        self.cycle = SECOND // self.hz
        self.cost = round(SECOND * self.cpi / self.hz)
        self.plan()

    def overflow(self, timer: int) -> int:
        return 1 << 100 if timer == TIM1 else super().overflow(timer)   # `_turn` does that one

    def sending_pin(self, usart: str) -> tuple[str, int]:
        return {"UART6": ("E", 2), "UART4": ("D", 0), "UART5": ("C", 12)}[usart]

    # -- registers ------------------------------------------------------------------------------
    def register(self, block: int, offset: int, addr: int) -> int:
        if block in ADCS:
            state = self.adc[block]
            if offset == 0:
                return state[0]
            if offset in (0x3C, 0x40):
                return state[offset // 4 - 14]
            if offset == 8:
                return self.regs.get(addr, 0) & ~0xC         # calibration is over at once
            if offset == 0x58:
                return 0x20 if self.regs.get(block + 8, 0) & 1 else 0   # ready
            if offset == 0x4C:
                return self.temperature()
        if block == SPI2:
            if offset == 8:
                return (self.t >= self.spi_free) * 3
            if offset == 0xC:
                return self.spi
        if block == RCC and offset in (0x28, 0x2C, 0x30) or addr in (CPACR, DEBUG) or block == FLASHC and offset in (0x20, 0x24):
            return self.regs.get(addr, 0)
        if block == FLASHC and offset == 0x1C:
            return 0x03FFFFFC
        return super().register(block, offset, addr)

    def store(self, addr: int, size: int, value: int) -> None:
        block, offset = self.block(addr), addr - self.block(addr)
        if addr == FLASHC + 0xC:       # clears the "done" and error marks, which we never raise
            return
        if addr in (CPACR, DEBUG) or block == RCC and offset in (0x28, 0x2C, 0x30) or block == FLASHC and offset in (0x20, 0x24):
            self.regs[addr] = value
            if addr == RCC + 0x28:
                for base, n in ADCS.items():
                    if value >> 11 + n & 1:
                        self.clear(base)
                        self.adc[base] = [0, 0, 0]
            return
        if self.clocked(block):
            if block in ADCS and offset == 0:
                self.adc[block][0] &= value
                self._ask()
                return
            if block in ADCS and offset == 8:
                if ADCS[block] == 4 and value >> 20 & 1 and value & 1:
                    self.regs[addr] = value
                    self._warmth(self.epoch)
                    return
            if block == SPI2 and offset == 0xC:
                if self.t < self.spi_free:
                    self.world.misuse[f"{self.name}: sensor byte sent over an unsent one"] += 1
                self.spi = self.sensor.exchange(value & 0xFF)
                self.spi_free = self.t + 8 * (2 << (self.regs.get(SPI2, 0) >> 3 & 7)) * SECOND // (self.hz // self.apb1_divider)
                return
            if block == TIM1 and offset == 0 and value & 1 and not self.turning:
                self.regs[addr] = value
                self.turning = True
                self._turn(self.epoch)
                return
        if (which := self._selector(block, offset)) is not None:
            self.regs[addr] = value
            return
        super().store(addr, size, value)
        if block == PORTS["E"]:
            self.sensor.select(self.output("E", 10) == 0)

    def _selector(self, block: int, offset: int) -> int | None:
        """The fifth register of a DMA channel: which part may ask it. We check the pairs by address instead."""
        n, r = divmod(offset - 8, 20)
        return n if block in (DMA, DMA2) and 0 <= n < 8 and r == 16 else None

    def lines(self) -> None:
        self._ask(False)
        super().lines()

    def _ask(self, now: bool = True) -> None:
        if any(self.adc[b][0] & 4 and self.regs.get(b + 4, 0) & 0x80 for b in (0x40020800, 0x40020C00)):
            self.cpu.pending.add(16 + CURRENT)
        else:
            self.cpu.pending.discard(16 + CURRENT)
        if now:
            super().lines()

    def dma_send(self, n: int, to: int, source: int, count: int) -> None:
        if n not in self.TX_CHANNEL.values():
            self.world.lacks(f"{self.name}: DMA channel {n} to {to:#x}")
            return
        super().dma_send(n, to, source, count)

    def program(self, addr: int, size: int, value: int) -> None:
        at = addr - FLASH_START
        if size != 4 or at & 3 or not self.unlocked or not self.flash_cr & 1 or self.flash[at:at + 4] != b"\xff" * 4:
            self.world.misuse[f"{self.name}: flash write the chip would refuse"] += 1
            return
        self.flash_busy(at, 4, WORD, value.to_bytes(4, "little"))

    def trip(self) -> None:
        """The comparators cut the stage off, which nothing in our model does by itself."""
        self.regs[TIM1 + 0x44] = self.regs.get(TIM1 + 0x44, 0) & ~0x8000

    # -- what the motor sees ------------------------------------------------------------------------
    def duties(self) -> tuple[float, float, float] | None:
        """Share of the time each phase is high, or None while the six switches are all off."""
        r = self.regs
        if r.get(TIM1 + 0x20, 0) & OUTPUTS != OUTPUTS or not r.get(TIM1 + 0x44, 0) >> 15 & 1:
            return None
        top = r.get(TIM1 + 0x2C, 0) or 1
        return tuple(min(1.0, (r.get(TIM1 + at, 0) & 0xFFFF) / top) for at in (0x34, 0x38, 0x3C))  # type: ignore[return-value]

    @property
    def brake(self) -> float:
        """Share of the time the supply's burn-off output is on."""
        on = self.regs.get(TIM4, 0) & 1 and self.regs.get(TIM4 + 0x20, 0) >> 4 & 1
        return min(1.0, self.regs.get(TIM4 + 0x38, 0) / (self.regs.get(TIM4 + 0x2C, 0) + 1)) if on else 0.0

    def _turn(self, epoch: int) -> None:
        """One round of the PWM timer: up, a converter request near the top, and down again."""
        if epoch != self.epoch or not self.alive:
            return
        if not self.regs.get(TIM1, 0) & 1:
            self.turning = False
            return
        length = 2 * max(1, self.regs.get(TIM1 + 0x2C, 0)) * SECOND // self.hz
        self.pwm(length, self.duties())
        phase_b, phase_c, supply = self.currents()
        for base, first, second in ((0x40020800, phase_b, supply), (0x40020C00, phase_c, 0)):
            if self.regs.get(base + 8, 0) & 1 and self.regs.get(base + 8, 0) >> 15 & 1:
                if self.adc[base][0] & 4 and base == 0x40020800 and self.regs.get(base + 4, 0) & 0x80:
                    self.world.misuse[f"{self.name}: a current reading came before the last was used"] += 1
                self.adc[base] = [self.adc[base][0] | 0xC, first, second]
        if self.regs.get(TIM1 + 0xC, 0) & 1:
            self.overflowed.add(TIM1)
        self._ask()
        self.world.after(length, lambda: self._turn(epoch))

    def _warmth(self, epoch: int) -> None:
        """Converter 4 fills its list by DMA, over and over. Ours refreshes it every 10 ms."""
        if epoch != self.epoch:
            return
        for n in range(9, 17):
            control, count, source, at, _ = self.dma[n]
            if control & 1 and source == 0x40021C4C:
                self.ram[at - RAM_START:at - RAM_START + 2 * count] = self.temperature().to_bytes(2, "little") * count
                break
        else:
            self.world.after(US, lambda: self._warmth(epoch))
            return
        self.world.after(10_000 * US, lambda: self._warmth(epoch))


class StockMotor:
    """The motor chip running stock's own program or ours (`own`), with the stage, sensor and motor it controls.

    Takes the place of `parts.MotorChip` in the wheel. `plant` must be a `physics.ThreePhase`.
    """
    FULL_SCALE = 41.2          # A per phase at the converter's end: the program's own factor 412, read as tenths (A-53)
    SUPPLY_SCALE = 69 / 4096   # V per count, from the program's factor 69 (EV-181)

    def __init__(self, world: World, program: bytes, plant: ThreePhase, hands: Callable[[], float] = lambda: 0.0, own: bool = False, **settings):
        self.world, self.plant, self.hands, self.own = world, plant, hands, own
        self.chip = chip = MotorProcessor(world, program, **settings)
        chip.sensor.angle = lambda: round(plant.angle / math.tau * 16384) & 0x3FFF
        chip.currents, chip.pwm = self._currents, self._pwm
        self.on = self.aligned = False
        self.aligned_at = 0
        self.advanced = 0          # the plant has been worked out up to here
        self.log: list[tuple[int, bytes]] = []
        self.settings: bytes | None = None
        self.status = b""
        # Two listeners that only copy what passes, so that the scenarios can look at the messages
        self.main, self._told = Port(world, 4_000_000, self._from_main), Port(world, 4_000_000, self._from_motor)
        chip.usarts[MAIN_LINK].sinks.append(self._told.receive)

    def connect(self, main: Usart, panel: Usart | None, **faults) -> tuple[Wire, Wire]:
        """Wire the program's own serial ports to the real programs on the other chips."""
        link, accessory = self.chip.usarts[MAIN_LINK], self.chip.usarts[PANEL_PORT]
        wires = Wire(self.world, link.receive, **faults), Wire(self.world, main.receive, **faults)
        main.sinks += [wires[0], self.main.receive]
        link.sinks.append(wires[1])
        if panel:
            panel.sinks.append(Wire(self.world, accessory.receive))
            accessory.sinks.append(Wire(self.world, panel.receive))
        return wires

    def _from_main(self, message: bytes) -> None:
        self.log.append((self.world.now, message))
        if message[:2] == b"\x45\x01" and len(message) == 18:
            self.settings = message

    def _from_motor(self, message: bytes) -> None:
        if message[:2] == b"\x25\x01" and len(message) == 30:
            if message[2] & 0x20 and not self.aligned:
                self.aligned_at = self.world.now
            self.status, self.aligned = message, bool(message[2] & 0x20)

    def calibrate(self) -> StockMotor:
        """Start as a wheel that has found its start angle before, standing where its search for the center ends soonest.

        The program turns one way at 1.6 rad/s and doesn't look for the center in the first 2.8 s of that, so this
        takes 5.1 s. Other places take up to 4 s more, and the first start of all 8 s.
        """
        self.plant.angle = 4.55
        value = round(-self.plant.offset / self.plant.pairs / math.tau * 16384) & 0x3FFF
        self.chip.flash[START_ANGLE:START_ANGLE + 8] = CALIBRATED.to_bytes(4, "little") + value.to_bytes(4, "little")
        return self

    def angle(self) -> float:
        """What the program tells the main chip, as an angle."""
        return int.from_bytes(self.status[4:8], "little", signed=True) / 16384 * math.tau

    @property
    def request(self) -> float:
        """Share of full force the program asks its current controller for."""
        if not self.on or not self.chip.alive:
            return 0.0
        return struct.unpack("<f", self.chip.ram[:4])[0] / FULL if self.own else self.word(ASKED) / FULL

    @property
    def faults(self) -> int:
        """What stopped our program's motor, as bits (`enum fault` in openfw/motor/motor.h)."""
        return self.word(RAM_START + 4, 4)

    def _currents(self) -> tuple[int, int, int]:
        _, b, c = self.plant.phases()
        held = [max(0, min(4095, round(2048 - amps / self.FULL_SCALE * 2048))) for amps in (b, c)]
        return held[0], held[1], max(0, min(4095, round(self.plant.volts / self.SUPPLY_SCALE)))

    def _pwm(self, length: int, duties: tuple[float, float, float] | None) -> None:
        self.plant.drive(length / SECOND, duties, self.hands(), self.chip.brake)
        self.advanced = self.world.time

    def power(self, on: bool) -> None:
        self.on = self.main.on = self._told.on = on
        self.aligned = False
        self.chip.power(on)

    def coast(self, length: int) -> None:
        """For while the PWM timer doesn't run."""
        if self.world.time - self.advanced >= length:
            self.plant.drive(length / SECOND, None, self.hands(), 0.0)
            self.advanced = self.world.time

    def word(self, at: int, size: int = 2) -> int:
        """A variable of the program, for looking inside."""
        return int.from_bytes(self.chip.ram[at - RAM_START:at - RAM_START + size], "little", signed=True)
