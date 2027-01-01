"""Settings of a wheel that runs our open firmware, as the companion app sees them.

The only wheel in this file is a simulated one. The connection to a real one is `real_link.WheelSettings` (decision 0016).
"""
from __future__ import annotations

import threading
from typing import Protocol

from .identity import STOCK_LOOK, Firmware, Usb, game_force, recognise
from .settings import Settings, SettingsError, decode


class SettingsLink(Protocol):
    """What the app needs from a wheel: how it shows up on USB, what it says it is, and its 112 bytes.

    All of it goes to one device, so a wheel that is swapped can't be mistaken for the last one."""

    simulated: bool

    def usb(self) -> Usb: ...

    def identity(self) -> bytes | None:
        """The identity report, or None if refused. Only asked of a device whose `usb` looks like ours."""
        ...

    def read(self) -> bytes: ...

    def write(self, data: bytes) -> bool: ...


class SimulatedWheel:
    """Keeps settings in memory and refuses what the firmware refuses."""

    simulated = True

    def __init__(self, settings: Settings | None = None):
        self._data = (settings or Settings()).encode()

    def usb(self) -> Usb:
        return Usb(*STOCK_LOOK, 0x0014, 1, 4, 57, 64, 113)

    def identity(self) -> bytes:
        return Firmware((0, 1, 4), test_build=True).encode()

    def read(self) -> bytes:
        return self._data

    def write(self, data: bytes) -> bool:
        try:
            decode(data)
        except SettingsError:
            return False
        self._data = bytes(data)
        return True


class SettingsChanged(Exception):
    """The wheel's settings are no longer the ones the edit started from."""

    def __init__(self, current: Settings):
        super().__init__("the settings were changed on the wheel in the meantime")
        self.current = current


class SettingsNotSaved(Exception):
    """The wheel refused the settings, or reads back something else."""


class SettingsStore:
    """Reads and replaces settings, one request at a time."""

    def __init__(self, link: SettingsLink):
        self._link = link
        self._lock = threading.Lock()
        self.simulated = link.simulated

    def _firmware(self) -> Firmware:
        return recognise(self._link.usb(), self._link.identity)

    def force(self) -> dict | None:
        with self._lock:
            self._firmware()
            return game_force(self._link.identity())

    def load(self) -> tuple[Firmware, Settings]:
        with self._lock:
            return self._firmware(), decode(self._link.read())

    def save(self, new: Settings, expected: Settings) -> Settings:
        """Write `new` if this is our firmware and it still has `expected`, then read it back."""
        data = new.encode()
        with self._lock:
            self._firmware()  # every time: another wheel may be connected by now
            current = decode(self._link.read())
            if current != expected:
                raise SettingsChanged(current)
            if not self._link.write(data):
                raise SettingsNotSaved("the wheel refused these settings")
            if self._link.read() != data:
                raise SettingsNotSaved("the wheel did not keep these settings")
            return new
