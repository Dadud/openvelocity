"""The radio chip, a WCH CH58x, for running stock's own radio program on the virtual wheel. Simulation only.

The program's own code runs unchanged: start-up, its four serial ports and every message it puts together. The maker's
closed radio library does not. It touches undocumented radio hardware, so the calls into it are answered here from
what the public examples say each does (`Library`): a task list with events and timers, and a radio that hands over
packets. Bluetooth for the phone app answers "fine" and nothing ever connects.

A register nobody modelled stops the run, as on the other chips.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..riscv_sim import Hart
from ..thumb_sim import SimError
from .air import Air
from .parts import Port, Wire, add_sum
from .world import MS, US, World

SECOND = 1_000_000 * US
FLASH, RAM, RAM_SIZE, DATA_FLASH = 0x1000, 0x20000000, 0x8000, 0x70000
BACK, DONE, IDLE = 0xFFFF0000, 0xFFFF0010, 0xFFFF0020     # where a called function returns to: us, not the program
TICK = 625 * US                                          # the library's unit of time (A-06)
MSTATUS, MTVEC, MEPC, MCAUSE = 0x300, 0x305, 0x341, 0x342
SAVED = (1, 5, 6, 7, *range(10, 18), *range(28, 32))     # what the chip keeps by itself during an interrupt
SYSTEM, TIMER0, UARTS, AIR, CONTROL = 0x40001000, 0x40002000, 0x40003000, 0x4000C000, 0xE000E000
TIMER, SERIAL = 16, (26, 27, 33, 34)
FIFO, LEVELS = 8, (1, 2, 4, 7)


class Uart:
    """One of the four serial ports: eight bytes each way, and an interrupt at a level or after a pause."""

    def __init__(self, chip: RadioChip, number: int):
        self.chip, self.number = chip, number
        self.sinks: list[Callable[[int, int, int], None]] = []
        self.reset()

    def reset(self) -> None:
        self.regs = bytearray(16)
        self.got: list[int] = []
        self.out: list[int] = []
        self.pause, self.last, self.busy, self.heard, self.overrun = False, 0, False, 0, False
        self.empty = False                               # it has nothing left to send, and hasn't been told so

    @property
    def baud(self) -> int:
        divisor = int.from_bytes(self.regs[12:14], "little") * self.regs[14]
        return self.chip.hz // 8 // divisor if divisor else 0

    def load(self, at: int) -> int:
        if at == 4:                                      # why it interrupts
            if self.regs[1] & 1 and self.got and (self.pause or self.level()):
                return 0x04 if self.level() else 0x0C
            told, self.empty = self.empty and self.regs[1] >> 1 & 1, False
            self.chip.lines()
            return 0x02 if told else 0x01
        if at == 5:
            return bool(self.got) | self.overrun << 1 | (not self.out) << 5 | (not self.out and not self.busy) << 6
        if at == 8:
            self.pause = False
            self.heard = self.chip.world.time
            if self.got:
                self.last = self.got.pop(0)
            self.chip.lines()
            return self.last
        if at == 10:
            return len(self.got)
        if at == 11:
            return len(self.out)
        return self.regs[at]

    def store(self, at: int, value: int) -> None:
        if at == 8:
            if len(self.out) >= FIFO:
                self.chip.world.misuse[f"radio: port {self.number} sends more than fits"] += 1
                return
            self.out.append(value)
            self.empty = False
            if not self.busy:
                self._next(self.chip.epoch, self.chip.world.time)
            return
        if at == 2 and value & 2:
            self.got.clear()
        if at == 1 and value & 2 and not self.regs[1] & 2 and not self.out:
            self.empty = True
        self.regs[at] = value
        self.chip.lines()

    def level(self) -> bool:
        return len(self.got) >= LEVELS[self.regs[2] >> 6]

    def asks(self) -> bool:
        wants = self.regs[1]
        return bool(self.regs[0] >> 3 & 1 and (wants & 1 and self.got and (self.level() or self.pause) or wants & 2 and self.empty))

    def _next(self, epoch: int, when: int) -> None:
        if epoch != self.chip.epoch:
            return
        self.busy = bool(self.out)
        if self.out and self.baud:
            byte, baud, end = self.out.pop(0), self.baud, when + 10 * SECOND // self.baud
            self.chip.world.at(end, lambda: self._sent(epoch, byte, baud, end))
            if not self.out:
                self.empty = True
                self.chip.lines()

    def _sent(self, epoch: int, byte: int, baud: int, when: int) -> None:
        if epoch == self.chip.epoch:
            for sink in self.sinks:
                sink(byte, baud, when)
            self._next(epoch, when)

    def receive(self, byte: int, baud: int, when: int) -> None:
        chip = self.chip
        if not chip.running or not self.baud:
            return
        if abs(baud / self.baud - 1) > 0.04:
            chip.world.misuse[f"radio: port {self.number} hears another speed"] += 1
            return
        if len(self.got) >= FIFO:
            self.overrun = True
            chip.world.misuse[f"radio: port {self.number} lost a byte"] += 1
        else:
            self.got.append(byte)
        self.heard, self.pause = chip.world.time, False
        wait, epoch = 40 * SECOND // self.baud, chip.epoch

        def quiet() -> None:
            if epoch == chip.epoch and self.got and chip.world.time - self.heard >= wait:
                self.pause = True
                chip.lines()
        chip.world.after(wait, quiet)
        chip.lines()


class RadioChip(Hart):
    """Chip and core in one, on the virtual wheel's clock."""

    watched = False                                              # its watchdog runs

    def __init__(self, world: World, program: bytes, *, cpi: float = 1.5, address: int = 0x12345678):
        super().__init__()
        self.world, self.name, self.cpi = world, "radio", cpi
        self.flash = bytes(program)
        self.data_flash = bytearray(b"\xff" * 0x8000)
        self.data_flash[:4] = address.to_bytes(4, "little")      # of the rim it was paired with
        self.ram = bytearray(RAM_SIZE)
        self.uarts = [Uart(self, i) for i in range(4)]
        self.library: Any = Library(self)                        # or `air.Air`, for a program that brings its own radio driver
        self.t = self.limit = self.epoch = 0
        self.running = False
        self.restarts: list[tuple[int, str]] = []
        world.chips.append(self)

    def power(self, on: bool = True) -> None:
        self.running, self.epoch = on, self.epoch + 1
        if on:
            self.t = self.world.time
            self.x, self.pc = [0] * 32, FLASH
            self.csrs = {MSTATUS: 0, MTVEC: 0, MEPC: 0, MCAUSE: 0, 0x804: 0, 0xBC0: 0}
            self.ram[:] = self.world.rng.randbytes(RAM_SIZE)
            self.system_regs, self.timer = bytearray(0x1000), bytearray(0x20)
            self.hz, self.enabled, self.active, self.pending = 8_000_000, 0, [], set()
            self.cost = round(self.cpi * SECOND / self.hz)
            self.priority = bytearray(256)
            for uart in self.uarts:
                uart.reset()
            self.library.reset()
            self.waiting, self.watched, self.fed = False, False, 0

    def restart(self, why: str) -> None:
        """The chip resets itself, now: by software or by its watchdog."""
        self.restarts.append((self.world.time, why))
        self.power(True)

    def patience(self) -> int:
        return 256 * 131072 * SECOND // self.hz

    # -- running ----------------------------------------------------------------------------------
    def run(self, until: int) -> None:
        self.limit = until
        hooks = self.library.calls
        if self.watched and self.t - self.fed > self.patience():
            self.restart("watchdog")
            return
        while self.t < self.limit:
            if (self.pending or self.library.news) and self._interrupt():
                continue
            if self.waiting:                            # the task list is empty: nothing to do until something happens
                self.t = self.limit
                return
            pc = self.pc
            if pc in hooks:
                self.library.call(pc)
            elif pc >= BACK:
                self.library.back(pc)
            else:
                self.step()
            self.t += self.cost

    def lines(self) -> None:
        """Which interrupts ask now."""
        for number, uart in zip(SERIAL, self.uarts):
            (self.pending.add if uart.asks() else self.pending.discard)(number)
        if self.world.active is not self and self.running:
            self.t = max(self.t, self.world.time)

    def _interrupt(self) -> bool:
        if not self.csrs[MSTATUS] >> 3 & 1 or self.active:      # one at a time; stock gives two levels, the difference is microseconds
            return False
        if self.library.news:
            self._enter(0, self.library.callback)
            self.library.tell(*self.library.news.pop(0))
            return True
        ready = [n for n in self.pending if self.enabled >> n & 1]
        if not ready:
            return False
        number = min(ready, key=lambda n: (self.priority[n], n))
        table = self.csrs[MTVEC]
        if table & 3 != 3:
            raise SimError("radio: interrupts without the table of addresses this program uses")
        self._enter(number, self.read(table - 3 + 4 * number, 4))
        if number == TIMER:
            self.pending.discard(TIMER)
        return True

    def _enter(self, number: int, handler: int) -> None:
        self.active.append((number, self.pc, [self.x[r] for r in SAVED]))
        self.waiting, self.pc = False, handler
        self.t += 20 * self.cost

    def system(self, op: int) -> None:
        if op == 0x30200073:                                     # MRET
            if self.active:
                _, self._next, kept = self.active.pop()
                for r, value in zip(SAVED, kept):
                    self.x[r] = value
            else:
                self._next = self.csrs[MEPC]
                self.csrs[MSTATUS] |= 8
        elif op == 0x10500073:
            self.waiting = not any(self.enabled >> n & 1 for n in self.pending)
        else:
            super().system(op)

    # -- memory -------------------------------------------------------------------------------------
    def fetch(self, addr: int) -> int:
        if RAM <= addr < RAM + RAM_SIZE:
            at = addr - RAM
            return self.ram[at] | self.ram[at + 1] << 8
        at = addr - FLASH
        if not 0 <= at < len(self.flash) - 1:
            raise SimError(f"radio: runs at {addr:#x}")
        return self.flash[at] | self.flash[at + 1] << 8

    def read(self, addr: int, size: int) -> int:
        if RAM <= addr <= RAM + RAM_SIZE - size:
            return int.from_bytes(self.ram[addr - RAM:addr - RAM + size], "little")
        if FLASH <= addr <= FLASH + len(self.flash) - size:
            return int.from_bytes(self.flash[addr - FLASH:addr - FLASH + size], "little")
        if DATA_FLASH <= addr <= DATA_FLASH + 0x8000 - size:
            return int.from_bytes(self.data_flash[addr - DATA_FLASH:addr - DATA_FLASH + size], "little")
        if UARTS <= addr < UARTS + 0x1000 and addr & 0x3FF < 16:
            uart, at = self.uarts[addr - UARTS >> 10], addr & 15
            return uart.load(at) if size == 1 else sum(uart.load(at + i) << 8 * i for i in range(size))
        if SYSTEM <= addr < SYSTEM + 0x1000:
            return self._system_read(addr - SYSTEM, size)
        if TIMER0 <= addr < TIMER0 + 0x20:
            return int.from_bytes(self.timer[addr - TIMER0:addr - TIMER0 + size], "little")
        if AIR <= addr < AIR + 0x2000 and size == 4 and hasattr(self.library, "load"):
            return self.library.load(addr - AIR)
        if addr in (CONTROL, CONTROL + 4):
            return self.enabled >> 8 * (addr - CONTROL) & 0xFFFFFFFF
        self.world.lacks(f"radio: read {addr:#x} at {self.pc:#x}")
        return 0

    def _system_read(self, at: int, size: int) -> int:
        if at in (0x38, 0x3A):                                   # the slow clock, 32,768 a second
            return self.world.time * 32768 // SECOND >> 8 * (at - 0x38) & (1 << 8 * size) - 1
        if at == 0x2F and size == 1:                             # bit 7: the slow clock itself
            return self.system_regs[at] & 127 | (self.world.time * 65536 // SECOND & 1) << 7
        if at in PLAIN:
            return int.from_bytes(self.system_regs[at:at + size], "little")
        self.world.lacks(f"radio: read {SYSTEM + at:#x} at {self.pc:#x}")
        return 0

    def write(self, addr: int, size: int, value: int) -> None:
        if RAM <= addr <= RAM + RAM_SIZE - size:
            self.ram[addr - RAM:addr - RAM + size] = value.to_bytes(size, "little")
        elif UARTS <= addr < UARTS + 0x1000 and addr & 0x3FF < 16:
            for i in range(size):
                self.uarts[addr - UARTS >> 10].store((addr & 15) + i, value >> 8 * i & 255)
        elif SYSTEM <= addr < SYSTEM + 0x1000 and addr - SYSTEM in PLAIN:
            self.system_regs[addr - SYSTEM:addr - SYSTEM + size] = value.to_bytes(size, "little")
            if addr == SYSTEM + 8:
                self._clock(value)
            elif addr == SYSTEM + 0x46 and value & 1:
                self.world.after(1 * US, lambda epoch=self.epoch: self.restart("itself") if epoch == self.epoch else None)
            elif addr == SYSTEM + 0x46 and value & 2:
                self.watched, self.fed = True, self.t
        elif addr == SYSTEM + 0x43:
            self.fed = self.t
        elif AIR <= addr < AIR + 0x2000 and size == 4 and hasattr(self.library, "store"):
            self.library.store(addr - AIR, value)
        elif addr == CONTROL + 0xD10 and not value & 4:
            pass                                                 # sleep stops the core only
        elif addr == 0x40001807 or 0xE000F000 <= addr < 0xE000F018:
            pass                                                 # how long a flash read takes; the tick counter, which nothing reads
        elif TIMER0 <= addr < TIMER0 + 0x20:
            self._timer(addr - TIMER0, size, value)
        elif CONTROL + 0x100 <= addr < CONTROL + 0x108:
            self.enabled |= value << 8 * (addr - CONTROL - 0x100)
        elif CONTROL + 0x180 <= addr < CONTROL + 0x188:
            self.enabled &= ~(value << 8 * (addr - CONTROL - 0x180))
        elif CONTROL + 0x400 <= addr < CONTROL + 0x500 and size == 1:
            self.priority[addr - CONTROL - 0x400] = value
        else:
            self.world.lacks(f"radio: write {value:#x} to {addr:#x} at {self.pc:#x}")

    def _clock(self, value: int) -> None:
        if value & 0xC0 != 0x40:
            self.world.lacks(f"radio: clock setting {value:#x}")
            return
        self.hz = 480_000_000 // (value & 31 or 32)              # the maker's name for 0x46 is "PLL, 80 MHz"
        self.cost = round(self.cpi * SECOND / self.hz)

    def _timer(self, at: int, size: int, value: int) -> None:
        was = self.timer[0]
        self.timer[at:at + size] = value.to_bytes(size, "little")
        if at == 6:
            return                                               # clears its flag; the model keeps none
        if at == 0 and self.timer[0] & 6 == 4 and was & 6 != 4:
            self._round(self.epoch)

    def _round(self, epoch: int) -> None:
        period = int.from_bytes(self.timer[12:16], "little") & 0x3FFFFFF

        def end() -> None:
            if epoch == self.epoch and self.timer[0] & 6 == 4:
                if self.timer[2] & 1:
                    self.pending.add(TIMER)
                    self.lines()
                self._round(epoch)
        self.world.after(max(period, 1) * SECOND // self.hz, end)


# Clock, power, pins, slow clock: kept as written. Nothing here follows from a wrong value but the clock above.
PLAIN = {0x08, 0x0A, 0x1A, 0x1B, 0x2C, 0x2D, 0x2E, 0x2F, 0x40, 0x44, 0x46, 0x47, 0x4B, 0x18, 0x30, 0x31, 0x32, 0x33, 0x34, 0x3C,
         *range(0xA0, 0xB8), *range(0xC0, 0xD8)}


class Library:
    """What the program asks of the maker's library. Names follow the maker's public examples."""

    def __init__(self, chip: RadioChip):
        self.chip = chip
        nothing = lambda *_: 0  # noqa: E731
        self.calls: dict[int, Callable[..., int | None]] = {
            0x7722: self.register, 0x717A: self.set_event, 0x729C: self.start_timer, 0x20001484: self.loop,
            0x6CF4: nothing, 0x6C82: nothing,                    # no messages between tasks
            0x20000ED4: self.flash,
            0x1D370: self.radio_set, 0x1D756: self.radio_receive, 0x1D48E: self.radio_send, 0x1DEEE: self.radio_stop,
            0x1E250: lambda *_: self._hop("receive"), 0x1E646: lambda *_: self._hop("send"), 0x1EA20: nothing,
        }
        self.calls |= dict.fromkeys(QUIET, nothing)
        self.reset()

    def reset(self) -> None:
        self.tasks: list[int] = []
        self.events: list[int] = []
        self.timers: dict[tuple[int, int], int] = {}
        self.at = 0
        self.waiting_for: tuple[int, int] | None = None
        self.callback, self.listening, self.answer, self.hopping = 0, False, b"", False
        self.news: list[tuple[int, bytes]] = []                  # for the program's radio callback, in an interrupt of its own
        self.used: set[int] = set()

    def call(self, pc: int) -> None:
        x = self.chip.x
        self.used.add(pc)
        result = self.calls[pc](*x[10:14])
        if result is not None:
            x[10], self.chip.pc = result & 0xFFFFFFFF, x[1]

    # -- tasks ------------------------------------------------------------------------------------
    def register(self, function: int, *_: int) -> int:
        self.tasks.append(function)
        self.events.append(0)
        return len(self.tasks) - 1

    def set_event(self, task: int, event: int, *_: int) -> int:
        if task >= len(self.tasks):
            return 3
        self.events[task] |= event
        self.chip.waiting = False
        return 0

    def start_timer(self, task: int, event: int, ticks: int, *_: int) -> int:
        if task >= len(self.tasks):
            return 0
        chip, mark = self.chip, (task, event)
        # The library counts whole ticks of its own, so the first one is cut short
        when = (chip.world.time // TICK + ticks) * TICK
        self.timers[mark], epoch = when, chip.epoch

        def over() -> None:
            if epoch == chip.epoch and self.timers.get(mark) == when:
                del self.timers[mark]
                self.set_event(task, event)
                chip.t = max(chip.t, chip.world.time)
        chip.world.at(when, over)
        return 1

    def loop(self, *_: int) -> None:
        """Runs in the program's endless loop. One task with something to do, lowest number first."""
        chip = self.chip
        task = next((i for i, e in enumerate(self.events) if e), None)
        if task is None:
            chip.waiting = True
            return
        self.waiting_for, events = (task, chip.x[1]), self.events[task]
        self.events[task] = 0
        chip.x[10], chip.x[11], chip.x[1], chip.pc = task, events, BACK, self.tasks[task]

    def back(self, pc: int) -> None:
        chip = self.chip
        if pc == BACK and self.waiting_for:
            task, chip.pc = self.waiting_for
            chip.x[1] = chip.pc
            self.events[task] |= chip.x[10] & 0xFFFF             # what it did not get to
            self.waiting_for = None
        elif pc == DONE and chip.active:
            _, chip.pc, kept = chip.active.pop()
            for r, value in zip(SAVED, kept):
                chip.x[r] = value
        else:
            raise SimError(f"radio: returned to {pc:#x}")

    # -- flash ------------------------------------------------------------------------------------
    def flash(self, command: int, addr: int, buffer: int, length: int) -> int:
        chip = self.chip
        if command == 6:                                         # the chip's own number, made up
            for i in range(length or 8):
                chip.write(buffer + i, 1, 0x10 + i)
        elif command == 1 and addr >= DATA_FLASH:
            chip.data_flash[addr - DATA_FLASH:addr - DATA_FLASH + max(length, 256)] = b"\xff" * max(length, 256)
        elif command == 2 and addr >= DATA_FLASH:
            for i in range(length):
                chip.data_flash[addr - DATA_FLASH + i] &= chip.read(buffer + i, 1)
        else:
            chip.world.lacks(f"radio: flash command {command} at {addr:#x}")
        return 0

    # -- the 2.4 GHz link to the rim ------------------------------------------------------------------
    def radio_set(self, config: int, *_: int) -> int:
        self.callback, self.channel = self.chip.read(config + 16, 4), self.chip.read(config + 1, 1)
        self.address = self.chip.read(config + 8, 4)
        return 0

    def radio_receive(self, answer: int, length: int, *_: int) -> int:
        self.listening, self.answer = True, bytes(self.chip.read(answer + i, 1) for i in range(length & 255))
        return 0

    def radio_send(self, *_: int) -> int:
        self.listening = False
        return 0

    def radio_stop(self, *_: int) -> int:
        self.listening = False
        return 0

    def _hop(self, way: str) -> int:
        self.hopping = way == "receive"
        return 0

    def packet(self, data: bytes) -> bytes | None:
        """A packet from the rim, if the radio listens. Returns what goes back to it."""
        chip = self.chip
        if not chip.running or not self.listening or not self.callback:
            return None
        self.listening, epoch = False, chip.epoch

        def news(what: int, packet: bytes = b"") -> None:
            if epoch == chip.epoch:
                self.news.append((what, packet))
                chip.lines()
        news(3, bytes((0xC4, len(data), *data)))
        chip.world.after(300 * US, lambda: news(4))              # the answer has gone. Its time is a guess
        return self.answer

    def tell(self, what: int, packet: bytes) -> None:
        """The program's callback: what happened, a check result, and the packet."""
        chip, where = self.chip, RAM + RAM_SIZE - 0x100          # the library's own buffer, which we don't know
        chip.ram[where - RAM:where - RAM + len(packet)] = packet
        chip.x[10], chip.x[11], chip.x[12], chip.x[1] = what, 0, where, DONE


# Bluetooth for the phone app, pairing data, power, calibration: nothing the main chip ever hears of.
QUIET = (0x5CA0, 0x775E, 0x7A90, 0x9576, 0xB644, 0xC13C, 0xC21E, 0xC59A, 0xC716, 0xC9F4, 0xCA48, 0xD04A, 0xD7C2, 0xE628, 0xE6A4, 0xE6D6,
         0x109C0, 0x10A4C, 0x2254A, 0x22BE8, 0x23BA8, 0x23DF6, 0x23F2A, 0x24238)


class StockRadio:
    """Stock's radio program, or ours, with a stand-in rim and pedals around it. Takes the place of `parts.Radio`."""

    RIM_EVERY = 5 * MS

    def __init__(self, world: World, program: bytes, own: bool = False):
        self.world, self.chip = world, RadioChip(world, program)
        if own:                                                  # our program talks to the radio itself
            self.chip.library = Air(self.chip)
        self.buttons, self.dials, self.paddles, self.pedals = bytes(3), (0, 0), (1000, 1000), (0, 0, 0)
        self.accessories, self.types = bytes(8), b"\0\0"
        self.rim = True
        self.own_rim = None                                      # stock's rim program (`ch32.StockRim`) in place of `_rim`
        self.own_pedals = None                                   # a pedals program (`pedals.PedalsChip`) in place of `_pedal`
        self.answers: list[bytes] = []
        self.sent: list[tuple[int, bytes]] = []                  # every whole message to the main chip
        self._on = False
        self._told = Port(world, 921_600, lambda m: self.sent.append((world.now, m)))
        self.chip.uarts[1].sinks.append(self._told.receive)
        self._pedals = Port(world, 921_600)
        self._pedals.sink = self.chip.uarts[0].receive
        world.every(self.RIM_EVERY, self._rim, first=1 * MS)
        world.every(4 * MS, self._pedal, first=2 * MS)

    def connect(self, main) -> tuple[Wire, Wire]:
        out, back = Wire(self.world, self.chip.uarts[1].receive), Wire(self.world, main.receive)
        main.sinks.append(out)
        self.chip.uarts[1].sinks.append(back)
        return out, back

    @property
    def on(self) -> bool:
        return self._on

    @on.setter
    def on(self, on: bool) -> None:
        if on != self._on:
            self._on = on
            self.chip.power(on)
            if self.own_rim:
                self.own_rim.chip.power(on)                      # it lives off the base
            if self.own_pedals:
                self.own_pedals.power(on)                        # and so does this, we think

    def _rim(self) -> None:
        if not self._on or not self.rim or self.own_rim:
            return
        body = b"\x24\x01\0\0" + self.buttons + b"\0" + b"".join(p.to_bytes(2, "little") for p in self.paddles)
        answer = self.chip.library.packet(add_sum(body + bytes(d & 0xFF for d in self.dials), 1) + b"\0")
        if answer:
            self.answers.append(answer)

    def _pedal(self) -> None:
        if self._on and not self.own_pedals:
            self._pedals.send(add_sum(b"\x23\x01\0\0" + b"".join(p.to_bytes(2, "little") for p in self.pedals)))
