"""The chip's I2C port as a master, from ST's manual, and the two parts on the main chip's bus.

Only what the stock main program uses is here: one byte at a time, asked for by polling.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from .f103 import Chip

I2C1 = 0x40005400
HEADPHONES, AUTHENTICATION = 0x34, 0x40   # address bytes, as stock sends them
START, STOP, SOFT_RESET = 1 << 8, 1 << 9, 1 << 15
SB, ADDR, BTF, RXNE, TXE, NO_ANSWER = 1, 2, 4, 0x40, 0x80, 0x400
SECOND = 10**12

HELLO = bytes([3, 0, 6, 0, 5, 0, 2, 0, 20])        # what stock greets the console chip with


class Part(Protocol):
    def write(self, message: bytes) -> None: ...
    def read(self) -> bytes: ...   # what it has to say when read now; empty means no answer


class I2c:
    def __init__(self, chip: Chip):
        self.chip = chip
        self.parts: dict[int, Part] = {}   # by address byte
        self.reset()

    def reset(self) -> None:
        self.regs = {0: 0, 4: 0, 8: 0, 0xC: 0, 0x1C: 0, 0x20: 2}
        self.flags, self.busy, self.sending = 0, False, False
        self.done = 0                      # when the byte on the wire has gone
        self.message, self.address = bytearray(), 0
        self.answer = bytearray()

    def _byte(self) -> int:
        """Nine bits at the speed the program set up."""
        ccr = self.regs[0x1C]
        steps = 2 if not ccr >> 15 & 1 else 25 if ccr >> 14 & 1 else 3
        bus = self.chip.hz // self.chip.apb1_divider
        return 9 * SECOND * steps * max(1, ccr & 0xFFF) // bus

    def _wait(self) -> None:
        self.done = self.chip.t + self._byte()

    def load(self, offset: int) -> int | None:
        over = self.chip.t >= self.done
        if offset == 0x14:
            return self.flags if over else self.flags & SB
        if offset == 0x18:
            if over and self.flags & ADDR:
                self.flags &= ~ADDR
                if not self.sending:       # seen the address: the first byte comes in
                    self.flags = RXNE
                    self._wait()
            return self.busy | self.busy << 1 | (self.busy and self.sending) << 2
        if offset == 0x10:
            if not self.flags & RXNE or not over:
                return 0
            value = self.answer.pop(0) if self.answer else 0xFF   # nobody pulls the line down
            self._wait()
            return value
        return self.regs.get(offset)

    def store(self, offset: int, value: int) -> bool:
        if offset == 0:
            if value & SOFT_RESET:
                self.reset()
            if value & 1 and value & STOP:
                self._finish()
                self.flags, self.busy = self.flags & NO_ANSWER, False
            if value & 1 and value & START:
                self._finish()
                self.flags, self.busy = SB, True
            self.regs[0] = value & ~(START | STOP)
        elif offset == 0x10:
            self._data(value & 0xFF)
        elif offset == 0x14:
            self.flags &= value | 0xFF     # only the error flags are cleared by writing
        elif offset in self.regs:
            self.regs[offset] = value
        else:
            return False
        return True

    def _data(self, value: int) -> None:
        if self.flags & SB:
            self._wait()
            self.address, self.sending = value & 0xFE, not value & 1
            part = self.parts.get(self.address)
            self.answer[:] = part.read() if part and not self.sending else b""
            if part and self.sending or self.answer:
                self.flags = ADDR | TXE * self.sending
            else:
                self.flags = NO_ANSWER
                self.chip.world.lacks(f"{self.chip.name}: no answer from I2C part {self.address:#x}")
        elif self.busy and self.sending and self.address in self.parts:
            self._wait()
            self.message.append(value)
            self.flags = TXE | BTF

    def _finish(self) -> None:
        if self.message:
            self.parts[self.address].write(bytes(self.message))
        self.message.clear()


class Headphones:
    """Keeps the settings it was sent: 7 bits of register number and 9 of value. No sound is modelled."""

    def __init__(self) -> None:
        self.settings: dict[int, int] = {}
        self.chosen = 0

    def write(self, message: bytes) -> None:
        self.chosen = message[0] >> 1
        if len(message) == 2:
            self.settings[self.chosen] = (message[0] & 1) << 8 | message[1]

    def read(self) -> bytes:
        return self.settings.get(self.chosen, 0).to_bytes(2, "big")


class ConsoleChip:
    """Says "I'm here" and nothing else, because the stock main program restarts for ever without that.

    The real part lets a console check that the wheel is genuine. We don't have, copy or imitate that:
    this one answers the first greeting with a header and zeros, and leaves every later question
    unanswered. No console would accept it (AGENTS.md, rule 5).
    """

    GREETING = bytes([0, 0, 22, 0, 0x85, 0, 0, 0, 16]) + bytes(18)   # two lengths, zeros, and a checksum of 0

    def __init__(self) -> None:
        self.heard: list[bytes] = []

    def write(self, message: bytes) -> None:
        if len(message) > 1:               # one byte only chooses what to read
            self.heard.append(message)

    def read(self) -> bytes:
        return self.GREETING if self.heard and self.heard[-1][1:10] == HELLO else b""
