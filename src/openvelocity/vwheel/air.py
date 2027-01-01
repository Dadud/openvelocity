"""The radio registers of a CH58x and a CH32V208, as far as our own programs use them. Simulation only.

What they do comes from the public iSLER project (github.com/cnlohr/ch32fun), not from a data sheet: WCH documents none of
it. So this model and our driver share one source, and a run here can't show that the driver works on a chip (A-55).
It does catch a driver that forgets to listen, uses the wrong channel, address, speed or buffer, or touches a register
nobody described.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from .world import US

if TYPE_CHECKING:
    from .ch32 import RimChip
    from .ch58 import RadioChip, StockRadio

BB, LL, RF = 0x100, 0x200, 0x1000
DO, AUTO, STATUS, ASKS, MODE, COUNTDOWN, SEND_FROM, RECEIVE_TO = (LL + 4 * n for n in (0, 1, 2, 3, 20, 25, 28, 29))
# What the driver has to set for 1 Mbit/s, scrambled as in Bluetooth, before anything can arrive.
SETTINGS = {BB + 4: 0x555555, BB + 16: 0x3722D0, BB + 20: 0x8101901, BB + 24: 0x31624, BB + 32: 0x90083, BB + 36: 0x1006310, BB + 40: 0x28BE}
KNOWN = {*(BB + 4 * n for n in (0, 1, 2, 4, 5, 6, 8, 9, 10, 11, 13)), DO, AUTO, STATUS, ASKS, MODE, COUNTDOWN, SEND_FROM, RECEIVE_TO,
         *(RF + 4 * n for n in (1, 2, 3, 10, 11, 14, 20, 22, 36, 37, 39, *range(40, 50)))}
TURN = 300 * US                                          # from a packet to the end of its answer. A guess, as in `Library`


class Air:
    """Takes the place of `ch58.Library`: the same way in for the rim, but registers instead of calls."""

    BASE, INTERRUPT, TUNE, RECEIVE_MODE, SETTINGS = 0x4000C000, 21, 0xDD, 0xD9, SETTINGS

    def __init__(self, chip: RadioChip):
        self.chip = chip
        self.calls: dict[int, object] = {}
        self.reset()

    def reset(self) -> None:
        self.regs: dict[int, int] = {}
        self.news: list = []
        self.tuned = False
        self.count_from = (0, 0)

    def load(self, at: int) -> int:
        if at not in KNOWN:
            self.chip.world.lacks(f"{self.chip.name}: read {self.BASE + at:#x} at {self.chip.pc:#x}")
        if at == RF + 4 * 36:                            # both halves of the transmitter have settled, at a made-up value
            return 0x6000000 | 0x30 - (self.regs.get(RF + 4 * 14, 0) >> 8 & 0x1FF) % 0x40 // 8 if self.regs.get(MODE) == self.TUNE else 0
        if at == COUNTDOWN:
            count, since = self.count_from
            return max(0, count - (self.chip.t - since) * 2 // US)
        return self.regs.get(at, 0)

    def store(self, at: int, value: int) -> None:
        if at not in KNOWN:
            self.chip.world.lacks(f"{self.chip.name}: write {value:#x} to {self.BASE + at:#x} at {self.chip.pc:#x}")
        if at == STATUS:                                 # writing a bit clears it
            self.regs[at] = self.regs.get(at, 0) & ~value
            self.lines()
            return
        if at == COUNTDOWN:
            self.count_from = (value, self.chip.t)
        if at == MODE and value == self.TUNE:
            self.tuned = True
        if at == DO and value & 8:
            value = 0
        self.regs[at] = value

    def lines(self) -> None:
        asks = self.regs.get(STATUS, 0) & self.regs.get(ASKS, 0)
        (self.chip.pending.add if asks else self.chip.pending.discard)(self.INTERRUPT)
        self.chip.lines()

    @property
    def address(self) -> int:
        return self.regs.get(BB + 8, 0)

    @property
    def channel(self) -> int:
        return self.regs.get(BB, 0) & 0x7F

    @property
    def listening(self) -> bool:
        r = self.regs
        return r.get(DO) == 1 and r.get(MODE) == self.RECEIVE_MODE and self.ready

    @property
    def ready(self) -> bool:
        r = self.regs
        return (self.tuned and r.get(BB, 0) & 0xF180 == 0x1100
                and all(r.get(at) == value for at, value in self.SETTINGS.items()))

    def packet(self, data: bytes) -> bytes | None:
        """A packet from the rim, if the radio listens. Returns what goes back to it."""
        chip, regs = self.chip, self.regs
        if not chip.running or not self.listening:
            return None
        for i, byte in enumerate(bytes((0xFF, len(data))) + data + b"\xc4\x03"):   # and a few bytes of the chip's own
            chip.write(regs[RECEIVE_TO] + i, 1, byte)
        regs[DO], epoch = 0, chip.epoch
        self.tell(1)
        if not regs.get(AUTO, 0) & 1:
            return None
        start = regs[SEND_FROM]
        answer = bytes(chip.read(start + 2 + i, 1) for i in range(chip.read(start + 1, 1)))
        chip.world.after(TURN, lambda: self.tell(2) if epoch == chip.epoch else None)
        return answer

    def tell(self, what: int) -> None:
        self.regs[STATUS] = self.regs.get(STATUS, 0) | what
        self.lines()


class RimAir(Air):
    """The same radio in the rim's chip: other addresses and a few other values. This side speaks, then listens."""

    BASE, INTERRUPT, TUNE, RECEIVE_MODE, SEND_MODE = 0x40024000, 64, 0x5D, 0x59, 0x5A
    SETTINGS = {**SETTINGS, BB + 16: 0x3222D0}
    chip: RimChip

    def reset(self) -> None:
        super().reset()
        self.sent: list[tuple[int, bytes]] = []
        self.failed = 0
        self.damage = lambda answer: False               # a test's way to spoil answers in the air
        self.base: StockRadio | None = getattr(self, "base", None)

    def store(self, at: int, value: int) -> None:
        super().store(at, value)
        r = self.regs
        if at == DO and value == 2 and r.get(MODE) == self.SEND_MODE and self.ready and r[BB] & 0x800000 and not r[BB + 44] & 3:
            self._send()

    def _send(self) -> None:
        chip, regs, base = self.chip, self.regs, self.base
        start, epoch, answer = regs[SEND_FROM], chip.epoch, None
        data = bytes(chip.read(start + 2 + i, 1) for i in range(chip.read(start + 1, 1)))
        self.sent.append((chip.world.now, data))
        if base and base.rim and base.chip.running and (self.address, self.channel) == (base.chip.library.address, base.chip.library.channel):
            answer = base.chip.library.packet(data)
        self.failed += answer is None
        number = len(self.sent)

        def heard() -> None:
            # It has to listen still: the same packet's turn, and told to turn round by itself
            if epoch != chip.epoch or number != len(self.sent) or not regs.get(AUTO, 0) & 1:
                return
            bad = self.damage(answer)
            packet = bytes((0xC4, len(answer), *(answer if not bad else bytes(len(answer))), 0, 0, 0, 0x10 if bad else 0))
            for i, byte in enumerate(packet):
                chip.write(regs[RECEIVE_TO] + i, 1, byte)
            regs[DO] = 0
            self.tell(1)
        chip.world.after(TURN // 2, lambda: self.tell(2) if epoch == chip.epoch else None)
        if answer is not None:
            chip.world.after(TURN, heard)
