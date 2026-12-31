"""The chip's USB block and a computer on the other end of the cable. No device access.

The computer does what the USB 2.0 specification asks of one: it resets the bus, gives an address,
reads the descriptors, polls every millisecond, tries again when the wheel isn't ready, and checks
the alternating packet marks. Single bits on the wire and bus errors are not modelled.
"""
from __future__ import annotations

from collections.abc import Generator

from .f103 import PMA, USB, Chip
from .world import MS, US

RETRY = 50 * US        # how soon a computer asks again after "not ready"
GIVE_UP = 500 * MS


class Block:
    """Registers, seen from the chip."""

    def __init__(self, chip: Chip):
        self.chip = chip
        chip.usb = self
        self.reset()

    def reset(self) -> None:
        self.ep, self.cells = [0] * 8, [0] * 256
        self.cntr, self.istr, self.address, self.table = 3, 0, 0, 0

    @property
    def awake(self) -> bool:
        return self.chip.alive and self.chip.clocked(USB) and not self.cntr & 3

    def wants(self) -> bool:
        """Something happened that the program asked to be interrupted for."""
        done = 0x8000 if any(value & 0x8080 for value in self.ep) else 0
        return bool((self.istr | done) & self.cntr & 0xFF00)

    def load(self, addr: int) -> int:
        if addr >= PMA:
            return self.cells[(addr - PMA) // 4]
        at = addr - USB
        if at < 32:
            return self.ep[at // 4]
        if at == 0x44:
            for n, value in enumerate(self.ep):
                if value & 0x8080:
                    return self.istr | 0x8000 | n | bool(value & 0x8000) << 4
            return self.istr
        known = {0x40: self.cntr, 0x4C: self.address, 0x50: self.table}
        if at not in known:
            self.chip.world.lacks(f"{self.chip.name}: read of USB register {at:#x}")
        return known.get(at, 0)

    def store(self, addr: int, value: int) -> None:
        if addr >= PMA:
            self.cells[(addr - PMA) // 4] = value & 0xFFFF
            return
        at = addr - USB
        if at < 32:
            now = self.ep[at // 4]
            # states and marks flip where a 1 is written, "done" flags only clear, the rest is plain
            self.ep[at // 4] = (now ^ value) & 0x7070 | value & 0x070F | now & value & 0x8080 | now & 0x0800
        elif at == 0x40:
            self.cntr = value
        elif at == 0x44:
            self.istr &= value
        elif at == 0x4C:
            self.address = value
        elif at == 0x50:
            self.table = value
        else:
            self.chip.world.lacks(f"{self.chip.name}: write to USB register {at:#x}")

    def take(self, n: int) -> tuple[bytes, int] | str:
        """The computer asks endpoint n for a packet: data and its mark, or why not."""
        state = self.ep[n] >> 4 & 3
        if state != 3:
            return ("off", "stall", "wait")[state]
        at, count = self.cells[self.table // 2 + 4 * n] // 2, self.cells[self.table // 2 + 4 * n + 1]
        data = b"".join(c.to_bytes(2, "little") for c in self.cells[at:at + (count + 1) // 2])[:count]
        mark = self.ep[n] >> 6 & 1
        self.ep[n] = (self.ep[n] & ~0x30 | 0x20 | 0x80) ^ 0x40
        return data, mark

    def give(self, n: int, data: bytes, mark: int, setup: bool = False) -> str:
        state = self.ep[n] >> 12 & 3
        if self.ep[n] & 0x8000 or not setup and state != 3 or state == 0:
            return ("off", "stall", "wait", "wait")[state]
        if not setup and mark != self.ep[n] >> 14 & 1:
            return "ok"  # a repeat: the chip confirms and ignores it
        at, limit = self.cells[self.table // 2 + 4 * n + 2] // 2, self.cells[self.table // 2 + 4 * n + 3] & 0xFC00
        room = (limit >> 10 & 31) * (32 if limit >> 15 else 2) + (32 if limit >> 15 else 0)
        if len(data) > room:
            self.chip.world.misuse[f"{self.chip.name}: USB packet larger than its buffer"] += 1
            return "stall"
        for i in range(0, len(data), 2):
            self.cells[at + i // 2] = int.from_bytes(data[i:i + 2], "little")
        self.cells[self.table // 2 + 4 * n + 3] = limit | len(data)
        now = self.ep[n] & ~0x3800 | 0x2000 | 0x8000 | setup << 11
        # a setup packet also resets both marks to 1 and stops anything still going out
        self.ep[n] = now & ~0x30 | 0x20 | 0x4040 if setup else now ^ 0x4000
        return "ok"


class Refused(Exception):
    pass


class Computer:
    """Finds the wheel, keeps reading its controls, and sends reports a game queues."""

    def __init__(self, chip: Chip):
        self.block, self.world, self.chip = Block(chip), chip.world, chip
        self.plugged = self.awake = True
        self.reports: list[tuple[int, bytes]] = []   # (time, control report)
        self.gaps: list[int] = []
        self.outgoing: list[bytes] = []
        self.requests: list[tuple[tuple, list]] = []
        self.errors: list[str] = []
        self.ready_at: int | None = None
        self.descriptors: dict[str, bytes] = {}
        self._connection = 0
        self._seen = False
        self.world.every(MS, self._frame)

    # -- the cable ----------------------------------------------------------------------
    def _attached(self) -> bool:
        held_low = self.chip.pin_mode("A", 12) & 3 and self.chip.output("A", 12) == 0 if self.chip.alive else True
        return self.plugged and self.awake and self.block.awake and not held_low

    def _frame(self) -> None:
        attached = self._attached()
        if attached:
            self.block.istr |= 0x0200  # a new millisecond on the bus
            self.chip.lines()
        if attached and not self._seen:
            self._connection += 1
            self.world.after(100 * MS, lambda c=self._connection: self._enumerate(c))
        elif not attached and self._seen:
            self._connection += 1
            self.ready_at = None
            self.in_mark = self.out_mark = 0
            if self.block.awake:  # no more traffic: the chip notices after 3 ms
                self.world.after(3 * MS, self._suspend)
        self._seen = attached
        if self.ready_at is None or not attached:
            return
        got = self.block.take(1)
        if isinstance(got, tuple):
            data, mark = got
            if mark != self.in_mark:
                self.errors.append("a control report had the wrong mark and was dropped")
            else:
                self.in_mark ^= 1
                self.reports.append((self.world.now, data))
        if self.outgoing and self.block.give(1, self.outgoing[0], self.out_mark) == "ok":
            self.outgoing.pop(0)
            self.out_mark ^= 1

    def _suspend(self) -> None:
        if not self._seen and self.block.awake:
            self.block.istr |= 0x0800

    # -- requests -----------------------------------------------------------------------
    def _enumerate(self, connection: int) -> None:
        if connection == self._connection:
            self.block.istr |= 0x0400
            self.block.address = 0
            self.world.after(20 * MS, lambda: self._drive(self._session(connection), connection))

    def _drive(self, steps: Generator[int, None, None], connection: int) -> None:
        if connection != self._connection:
            return
        try:
            self.world.after(next(steps), lambda: self._drive(steps, connection))
        except StopIteration:
            pass
        except Refused as problem:
            self.errors.append(str(problem))

    def _session(self, connection: int) -> Generator[int, None, None]:
        device = yield from self.transfer(0x80, 6, 0x0100, length=64)
        yield from self.transfer(0x00, 5, 9)
        yield 2 * MS
        if self.block.address != 0x89:
            raise Refused("the wheel did not take its address")
        config = yield from self.transfer(0x80, 6, 0x0200, length=255)
        yield from self.transfer(0x00, 9, 1)
        report = yield from self.transfer(0x81, 6, 0x2200, length=int.from_bytes(config[25:27], "little"))
        self.descriptors = {"device": device, "config": config, "report": report}
        self.in_mark = self.out_mark = 0
        self.ready_at = self.world.now
        while True:
            if self.requests:
                what, answer = self.requests.pop(0)
                try:
                    answer.append((yield from self.transfer(*what)))
                except Refused:
                    answer.append(None)
            yield MS

    def request(self, kind: int, request: int, value: int = 0, data: bytes | None = None, length: int = 0) -> list:
        """Queue a request. The returned list gets the answer, or None if the wheel refused."""
        answer: list = []
        self.requests.append(((kind, request, value, data, length), answer))
        return answer

    def transfer(self, kind: int, request: int, value: int = 0, data: bytes | None = None,
                 length: int = 0) -> Generator[int, None, bytes]:
        length = len(data) if data is not None else length
        head = bytes([kind, request]) + value.to_bytes(2, "little") + bytes(2) + length.to_bytes(2, "little")
        name = f"request {kind:02x} {request:02x} {value:04x}"
        yield from self._until(lambda: self.block.give(0, head, 0, True), name)
        mark, answer = 1, b""
        if kind & 0x80:
            while True:
                part, seen = yield from self._until(lambda: self.block.take(0), name)
                if seen != mark:
                    raise Refused(f"{name}: wrong packet mark")
                mark ^= 1
                answer += part
                if len(part) < 64 or len(answer) >= length:
                    break
            yield from self._until(lambda: self.block.give(0, b"", 1), name)
        else:
            if data:
                for at in range(0, len(data), 64):
                    piece, mark = data[at:at + 64], 1 - at // 64 % 2
                    yield from self._until(lambda: self.block.give(0, piece, mark), name)
            part, seen = yield from self._until(lambda: self.block.take(0), name)
            if part or seen != 1:
                raise Refused(f"{name}: bad ending")
        return answer

    def _until(self, attempt, name: str):
        for _ in range(GIVE_UP // RETRY):
            yield RETRY
            got = attempt()
            if got == "stall":
                raise Refused(f"{name}: refused")
            if got not in ("wait", "off"):
                return got
        raise Refused(f"{name}: no answer in {GIVE_UP // MS} ms")
