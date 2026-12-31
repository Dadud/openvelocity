"""Settings of a wheel that runs our open firmware, as the companion app sees them.

There is no connection to a real wheel here. The only wheel is a simulated one, so the app can
be built and tested before any write to hardware is allowed (decisions 0003 and 0007).
"""
from __future__ import annotations

import threading
from typing import Protocol

from .settings import Settings, SettingsError, decode


class SettingsLink(Protocol):
    """The two things the app needs: read the 112 bytes, and offer new ones."""

    simulated: bool

    def read(self) -> bytes: ...

    def write(self, data: bytes) -> bool: ...


class SimulatedWheel:
    """Keeps settings in memory and refuses what the firmware refuses."""

    simulated = True

    def __init__(self, settings: Settings | None = None):
        self._data = (settings or Settings()).encode()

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

    def load(self) -> Settings:
        with self._lock:
            return decode(self._link.read())

    def save(self, new: Settings, expected: Settings) -> Settings:
        """Write `new` if the wheel still has `expected`, then read it back."""
        data = new.encode()
        with self._lock:
            current = decode(self._link.read())
            if current != expected:
                raise SettingsChanged(current)
            if not self._link.write(data):
                raise SettingsNotSaved("the wheel refused these settings")
            if self._link.read() != data:
                raise SettingsNotSaved("the wheel did not keep these settings")
            return new
