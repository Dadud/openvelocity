"""Settings of the open main firmware: one layout for the wheel's memory, USB and this package.

The 44 bytes are described in docs/decisions/0007-one-settings-format.md and used by
openfw/main/settings.h. This module only converts and checks them. It has no device access.
"""
from __future__ import annotations

from dataclasses import dataclass, field, fields, replace

REPORT_ID = 0x4F
VERSION = 1
SIZE = 44
PROFILES = 4

CONTROLS = {
    "none": 0, "back": 7, "select": 8, "up": 17, "right": 18, "down": 19, "left": 20,
    "e2_left": 21, "e2_right": 22, "e1_left": 23, "e1_right": 24,
}
"""Rim controls with a confirmed name. 1 to 16 are the bits of the rim's two button bytes."""

LAST_CONTROL = 24
_NAMES = {number: name for name, number in CONTROLS.items()}


class SettingsError(ValueError):
    """A value the wheel would refuse. The message is safe to show."""


def control_number(name: str) -> int:
    if name in CONTROLS:
        return CONTROLS[name]
    if name.startswith("rim_") and name[4:].isdecimal() and 1 <= int(name[4:]) <= 16:
        return int(name[4:])
    raise SettingsError(f"unknown control {name!r}")


def control_name(number: int) -> str:
    return _NAMES.get(number, f"rim_{number}")


def _whole(name: str, value: object, low: int, high: int) -> None:
    if type(value) is not int or not low <= value <= high:
        raise SettingsError(f"{name} must be a whole number from {low} to {high}")


@dataclass(frozen=True)
class Profile:
    rotation: int = 900
    force: int = 25
    spring: int = 25
    damper: int = 25
    smoothing: int = 100

    def check(self) -> None:
        _whole("rotation", self.rotation, 90, 2600)
        for name in ("force", "spring", "damper", "smoothing"):
            _whole(name, getattr(self, name), 0, 100)


@dataclass(frozen=True)
class MenuControls:
    """What each rim control does for the wheel's screen."""

    open: str = "select"
    previous: str = "up"
    next: str = "down"
    less: str = "left"
    more: str = "right"
    dial_less: str = "e2_left"
    dial_more: str = "e2_right"
    back: str = "back"


@dataclass(frozen=True)
class Settings:
    active: int = 0
    brightness: int = 100
    controls: MenuControls = field(default_factory=MenuControls)
    profiles: tuple[Profile, ...] = (Profile(),) * PROFILES

    def check(self) -> "Settings":
        _whole("active profile", self.active, 0, PROFILES - 1)
        _whole("brightness", self.brightness, 10, 100)
        if len(self.profiles) != PROFILES:
            raise SettingsError(f"there are always {PROFILES} profiles")
        for profile in self.profiles:
            profile.check()
        used = [n for f in fields(MenuControls) if (n := control_number(getattr(self.controls, f.name)))]
        if len(used) != len(set(used)):
            raise SettingsError("one control can't do two things")
        return self

    def with_profile(self, number: int, **changes: int) -> "Settings":
        _whole("profile", number, 0, PROFILES - 1)
        changed = list(self.profiles)
        changed[number] = replace(changed[number], **changes)
        return replace(self, profiles=tuple(changed)).check()

    def encode(self) -> bytes:
        self.check()
        out = bytes([VERSION, self.active, self.brightness, 0])
        out += bytes(control_number(getattr(self.controls, f.name)) for f in fields(MenuControls))
        for p in self.profiles:
            out += p.rotation.to_bytes(2, "little") + bytes([p.force, p.spring, p.damper, p.smoothing, 0, 0])
        assert len(out) == SIZE
        return out


def decode(data: bytes) -> Settings:
    """Read the 44 bytes, refusing anything the wheel itself would refuse."""
    if len(data) != SIZE:
        raise SettingsError(f"expected {SIZE} bytes, got {len(data)}")
    if data[0] != VERSION:
        raise SettingsError(f"unknown settings version {data[0]}")
    profiles = tuple(Profile(int.from_bytes(data[i:i + 2], "little"), *data[i + 2:i + 6])
                     for i in range(12, SIZE, 8))
    if any(number > LAST_CONTROL for number in data[4:12]):
        raise SettingsError("unknown control")
    controls = MenuControls(*(control_name(number) for number in data[4:12]))
    result = Settings(data[1], data[2], controls, profiles).check()
    if result.encode() != bytes(data):
        raise SettingsError("reserved bytes must be zero")
    return result
