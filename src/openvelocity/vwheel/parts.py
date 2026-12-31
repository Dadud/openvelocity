"""Wires, and stand-ins for the parts whose programs we can't run here. No device access.

A stand-in follows what was read from stock (docs/firmware) and is written from scratch. Where stock's
behavior is unknown it takes a setting instead of a silent choice, and adds the row of
docs/assumptions.md it depends on to `World.assumed`.
"""
from __future__ import annotations

from collections.abc import Callable
import math

from .f103 import SECOND, Usart
from .world import MS, US, World

Sink = Callable[[int, int, int], None]


def add_sum(body: bytes, size: int = 2) -> bytes:
    return body + (sum(body) & (1 << 8 * size) - 1).to_bytes(size, "little")


class Wire:
    """One direction of a serial link, with optional faults. Every fault is counted."""

    def __init__(self, world: World, sink: Sink, *, lose: float = 0, flip: float = 0, delay: int = 0, jitter: int = 0):
        self.world, self.sink = world, sink
        self.lose, self.flip, self.delay, self.jitter, self.cut = lose, flip, delay, jitter, False
        self.lost = self.flipped = self.carried = 0
        self._last = 0

    def __call__(self, byte: int, baud: int, when: int) -> None:
        rng = self.world.rng
        self.carried += 1
        if self.cut or self.lose and rng.random() < self.lose:
            self.lost += 1
            return
        if self.flip and rng.random() < self.flip:
            self.flipped += 1
            byte ^= 1 << rng.randrange(8)
        wait = self.delay + (rng.randrange(self.jitter) if self.jitter else 0)
        if wait:
            self._last = max(self._last, when + wait)
            self.world.at(self._last, lambda: self.sink(byte, baud, self._last))
        else:
            self.sink(byte, baud, when)


class Port:
    """A stand-in's end of a serial line: sends at line speed, and splits what it hears at pauses."""

    def __init__(self, world: World, baud: int, heard: Callable[[bytes], None] = lambda message: None):
        self.world, self.baud, self.heard = world, baud, heard
        self.sink: Sink = lambda byte, baud, when: None
        self.free, self.buffer, self.last = 0, bytearray(), 0
        self.wrong_speed = 0
        self.on = True

    def send(self, data: bytes) -> None:
        each = 10 * SECOND // self.baud
        at = max(self.world.now, self.free)
        for byte in data:
            at += each
            self.world.at(at, lambda byte=byte, at=at: self.sink(byte, self.baud, at))
        self.free = at

    def receive(self, byte: int, baud: int, when: int) -> None:
        if not self.on:
            return
        if abs(baud / self.baud - 1) > 0.03:
            self.wrong_speed += 1
            return
        self.buffer.append(byte)
        self.last = self.world.now
        self.world.after(3 * 10 * SECOND // self.baud, self._pause)

    def _pause(self) -> None:
        if self.buffer and self.world.now - self.last >= 3 * 10 * SECOND // self.baud:
            message, self.buffer = bytes(self.buffer), bytearray()
            self.heard(message)


def join(usart: Usart, port: Port, **faults) -> tuple[Wire, Wire]:
    """Connect a chip's serial port to a stand-in. Returns the wires chip to part, part to chip."""
    world = usart.chip.world
    out, back = Wire(world, port.receive, **faults), Wire(world, usart.receive, **faults)
    usart.sinks.append(out)
    port.sink = back
    return out, back


def s16(data: bytes) -> int:
    return int.from_bytes(data[:2], "little", signed=True)


def u16(data: bytes) -> int:
    return int.from_bytes(data[:2], "little")


COUNTS_PER_RAD = 45.5 * 180 / math.pi
FORCE_PASS, REFRESH = 2 * MS, 10 * MS   # EV-187


class MotorChip:
    """The stock motor program as the main chip sees it: position, effects, end stop, status.

    It follows documented messages and measured responses (EV-162 to EV-167, EV-186, EV-187). It is not
    the stock program: filters are one simplified stage, and effect details are the usual HID ones.
    `forget_after` is what stock may do when the main chip goes silent; EV-182 found a check
    without its effect, so it is a setting. None keeps the last force for ever.
    """

    def __init__(self, world: World, *, status_every: int = 2 * MS, aligns_in: int = 1500 * MS,
                 forget_after: int | None = None):
        self.world = world
        self.main = Port(world, 4_000_000, self.hear)
        self.panel = Port(world, 921_600, self.hear_panel)
        self.aligns_in, self.forget_after = aligns_in, forget_after
        self.on = False
        self.angle: Callable[[], float] = lambda: 0.0
        self.speed: Callable[[], float] = lambda: 0.0
        self.pedals = (0, 0, 0)
        self.log: list[tuple[int, bytes]] = []
        self.loader = False
        self._epoch = 0
        self.every = status_every
        self.power(False)

    def power(self, on: bool) -> None:
        self.on = self.main.on = self.panel.on = on
        self._epoch += 1
        self.aligned = self.aligning = False
        self.counter: int | None = None
        self.effects: dict[int, dict] = {}
        self.settings: bytes | None = None
        self.gain, self.enabled, self.paused = 1.0, True, False
        self.raw = self.request = self.held = 0.0   # share of full force, -1 to 1
        self.panel_bits, self.panel_time = bytes(5), 0
        self.heard_at = self.world.now
        self.loader = False
        if on:
            epoch = self._epoch
            self._repeat(epoch, self.every, self.report)
            self._repeat(epoch, FORCE_PASS, self.force)
            self.world.assumed.update({"A-06", "A-35"})

    def _repeat(self, epoch: int, period: int, action: Callable[[], None]) -> None:
        def again() -> None:
            if epoch == self._epoch and not self.loader:
                action()
                self.world.after(period, again)
        self.world.after(period, again)

    # -- messages -----------------------------------------------------------------------
    def report(self) -> None:
        position = round(self.angle() * COUNTS_PER_RAD) if self.aligned else 0
        panel = self.panel_bits if self.world.now - self.panel_time < 100 * MS else bytes(5)
        body = (b"\x25\x01" + bytes([self.aligned << 5 | self.aligning << 2, 0])
                + position.to_bytes(4, "little", signed=True) + panel + b"\0"
                + b"".join(p.to_bytes(2, "little") for p in self.pedals) + bytes(8))
        self.main.send(add_sum(body))

    def hear_panel(self, message: bytes) -> None:
        if len(message) == 10 and message[:2] == b"\x80\x36" and add_sum(message[:8]) == message:
            self.panel_bits, self.panel_time = message[2:7], self.world.now

    def hear(self, m: bytes) -> None:
        self.log.append((self.world.now, m))
        self.heard_at = self.world.now
        if m[:3] == b"\x36\x02\x03":
            self.panel.send(m[:3])
            self.loader = True
            self.request = self.raw = 0.0
        elif m[:2] == b"\x45\x0f" and not self.aligned and not self.aligning:
            self.aligning = True
            epoch = self._epoch
            self.world.after(self.aligns_in, lambda: epoch == self._epoch and self._found())
        elif m[:2] == b"\x45\x01" and len(m) == 18 and add_sum(m[:16]) == m:
            self.settings = m
        elif m[:2] == b"\x1e\x03" and len(m) >= 24:
            if m[2] != self.counter:
                self.counter = m[2]
                self.act(m[3:24])
            self.main.send(b"\x1e\x03\0")
        elif m[:2] in (b"\x1d\x02", b"\x1b\x01"):  # only stock sends these; it repeats them until answered
            self.main.send(m[:2] + b"\0")

    def _found(self) -> None:
        self.aligning, self.aligned = False, True

    # -- effects ------------------------------------------------------------------------
    def act(self, m: bytes) -> None:
        kind, slot = m[0], m[1]
        effect = self.effects.setdefault(slot, {}) if 1 <= kind <= 6 or kind == 10 else {}
        if kind == 1:
            effect.update(type=m[2], duration=u16(m[3:]), gain=m[9] / 255, direction=m[12] / 256)
        elif kind == 2:
            effect["envelope"] = (u16(m[2:]), u16(m[4:]), u16(m[6:]), u16(m[8:]))
        elif kind == 3:
            effect.setdefault("condition", {})[m[2] & 15] = tuple(s16(m[i:]) for i in (3, 5, 7)) + tuple(u16(m[i:]) for i in (9, 11, 13))
        elif kind == 4:
            effect["periodic"] = (u16(m[2:]), s16(m[4:]), u16(m[6:]), max(1, u16(m[8:])))
        elif kind == 5:
            effect["constant"] = s16(m[2:])
        elif kind == 6:
            effect["ramp"] = (s16(m[2:]), s16(m[4:]))
        elif kind == 10:
            if m[2] == 2:
                for other in self.effects.values():
                    other.pop("since", None)
            if m[2] in (1, 2):
                effect.update(since=self.world.now, repeats=m[3])
            else:
                effect.pop("since", None)
        elif kind == 11:
            if slot == 255:
                self.effects.clear()
            self.effects.pop(slot, None)
        elif kind == 12:
            if slot in (3, 4):
                for other in self.effects.values():
                    other.pop("since", None)
                if slot == 4:
                    self.effects.clear()
            self.enabled = {1: True, 2: False}.get(slot, self.enabled)
            self.paused = {5: True, 6: False}.get(slot, self.paused)
        elif kind == 13:
            self.gain = m[1] / 255

    def play(self, e: dict) -> float:
        if "since" not in e or "type" not in e:
            return 0.0
        ms = (self.world.now - e["since"]) / MS
        if e["duration"] != 0x7FFF and e["repeats"] != 255 and ms >= e["duration"] * max(1, e["repeats"]):
            return 0.0
        kind, level = e["type"], 0.0
        if kind == 1:
            level = e.get("constant", 0)
        elif kind == 2:
            start, end = e.get("ramp", (0, 0))
            level = start + (end - start) * min(1.0, ms / max(1, e["duration"]))
        elif kind <= 7:
            size, offset, phase, period = e.get("periodic", (0, 0, 0, 1))
            at = (ms / period + phase / 36000) % 1
            level = offset + size * (1 if at < 0.5 else -1, math.sin(2 * math.pi * at), 1 - 4 * abs(at - 0.5),
                                     2 * at - 1, 1 - 2 * at)[kind - 3]
        else:
            offset, right, left, most_right, most_left, dead = e.get("condition", {}).get(0, (0, 0, 0, 0, 0, 0))
            half = math.radians(u16(self.settings[4:]) / 2) if self.settings else math.radians(450)
            # Position and speed scales aren't known: full scale is half the rotation, and 20 rad/s.
            value = {8: self.angle() / half, 9: self.speed() / 20, 10: 0.0, 11: math.copysign(1, self.speed()) if abs(self.speed()) > 0.1 else 0}[kind]
            value = value * 10000 - offset
            value = 0 if abs(value) <= dead else value - math.copysign(dead, value)
            # position grows to the left here, as in the motor chip's count
            level = -max(-most_left, min(most_right, value * (right if value > 0 else left) / 10000))
        if kind <= 7 and "envelope" in e:
            first, last, rise, fall = e["envelope"]
            whole = abs(level)
            if rise and ms < rise:
                level = math.copysign(first + (whole - first) * ms / rise, level)
            elif fall and e["duration"] != 0x7FFF and ms > e["duration"] - fall:
                level = math.copysign(whole + (last - whole) * (ms - e["duration"] + fall) / fall, level)
        return level / 10000 * e["gain"]

    def force(self) -> None:
        silent = self.forget_after is not None and self.world.now - self.heard_at > self.forget_after
        if not self.aligned or not self.settings or silent:
            self.request = self.raw = 0.0
            return
        if self.world.now % REFRESH < FORCE_PASS:
            self.raw = sum(self.play(e) for e in self.effects.values()) if self.enabled and not self.paused else 0.0
        wanted = max(-1.0, min(1.0, self.raw * self.gain)) * self.settings[7] / 100
        self.held += (wanted - self.held) * 0.84          # first pass reaches 84% (EV-186)
        self.request = max(-1.0, min(1.0, self.held + s16(self.settings[2:]) / 10000))


class Radio:
    """Sends the 55-byte frame of rim, pedals, panel and accessories. Rate and pauses are guesses."""

    def __init__(self, world: World, every: int = 5 * MS):
        self.world, self.port, self.on = world, Port(world, 921_600), False
        self.buttons, self.dials, self.paddles, self.pedals = bytes(3), (0, 0), (1000, 1000), (0, 0, 0)
        self.accessories, self.types = bytes(8), b"\0\0"
        world.every(every, self.report)
        world.assumed.update({"A-04", "A-05", "A-06"})

    def report(self) -> None:
        if not self.on:
            return
        rim = b"\x24\x01\0\0" + self.buttons + b"\0" + b"".join(p.to_bytes(2, "little") for p in self.paddles)
        rim = add_sum(rim + bytes(d & 0xFF for d in self.dials), 1) + bytes(6)
        pedals = add_sum(b"\x23\x01\0\0" + b"".join(p.to_bytes(2, "little") for p in self.pedals))
        self.port.send(rim + pedals + bytes(12) + self.accessories + self.types)


class Screen:
    """The DWIN display: keeps its variables, answers reads, and shows a page."""

    def __init__(self, world: World, turned: bool = True):
        self.world, self.port, self.on = world, Port(world, 460_800, self.hear), False
        self.values: dict[int, int] = {0x80: 0 if turned else 1}
        self.page, self.light, self.pages, self.ignored = 0, 100, [], 0

    def hear(self, data: bytes) -> None:
        while self.on and data[:2] == b"\x5a\xa5" and len(data) >= 3 and len(data) >= 3 + data[2]:
            body, data = data[3:3 + data[2]], data[3 + data[2]:]
            command, at, rest = body[0], int.from_bytes(body[1:3], "big"), body[3:]
            if command == 0x83:
                words = b"".join(self.values.get(at + i, 0).to_bytes(2, "big") for i in range(rest[0]))
                self.port.send(b"\x5a\xa5" + bytes([4 + len(words), 0x83]) + body[1:4] + words)
            elif command == 0x82 and at == 0x84 and rest[:2] == b"\x5a\x01":
                self.page = int.from_bytes(rest[2:4], "big")
                self.pages.append((self.world.now, self.page))
            elif command == 0x82 and at == 0x82:
                self.light = rest[0]
            elif command == 0x82 and at == 0x80 and rest[:1] == b"\x5a":
                self.values[0x81] = int.from_bytes(rest[2:4], "big")
                self.values[0x80] = self.values[0x80] & ~3 | rest[3] & 3
            elif command == 0x82:
                for i in range(0, len(rest) - 1, 2):
                    self.values[at + i // 2] = int.from_bytes(rest[i:i + 2], "big")
        if data:
            self.ignored += 1
