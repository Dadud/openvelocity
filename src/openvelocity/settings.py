"""Settings of the open main firmware: one layout for the wheel's memory, USB and this package.

The 112 bytes are described in docs/decisions/0007-one-settings-format.md and used by
openfw/main/settings.h. This module only converts and checks them. It has no device access.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields, replace

REPORT_ID = 0x4F
VERSION = 2
SIZE = 112
PROFILES = 4
BINDS = 16

_CONTROL_NAMES = """none a b x y lt rt back select gear_down gear_up rs1_right rs1_left rs2_right rs2_left lsb rsb
    up right down left e2_left e2_right e1_left e1_right t1 t2 t3 t4 t5 b1 b2 b3 b4 view menu share guide""".split()
CONTROLS = {name: number for number, name in enumerate(_CONTROL_NAMES)}
"""The wheel's controls by the number the firmware uses."""

DIALS = ("e2_left", "e2_right", "e1_left", "e1_right")
TOGGLES = ("t1", "t2", "t3", "t4", "t5")
BUTTONS = tuple(n for n in _CONTROL_NAMES if n != "none" and n not in DIALS + TOGGLES)

GAME_BUTTONS = 124
MEDIA = {"volume_up": 129, "volume_down": 130, "mute": 131, "play_pause": 132, "next_track": 133, "previous_track": 134}
USUAL = "usual"
"""The control's own job, for a bind that only adds a long press."""
JOBS = {"none": 0, **{f"button_{n}": n for n in range(1, GAME_BUTTONS + 1)}, **MEDIA}
_JOB_NAMES = {number: name for name, number in JOBS.items()} | {255: USUAL}
SPARE_BUTTONS = tuple(f"button_{n}" for n in range(101, 117))
"""Buttons nothing on the wheel uses, for push-to-talk and the like."""


class SettingsError(ValueError):
    """A value the wheel would refuse. The message is safe to show."""


def _control(name: object, allowed: tuple[str, ...], what: str) -> int:
    if name != "none" and name not in allowed:
        raise SettingsError(f"{what} can't be {name!r}")
    return CONTROLS[name]


def _job(name: object, what: str, usual: bool = False) -> int:
    if usual and name == USUAL:
        return 255
    if not isinstance(name, str) or name not in JOBS:
        raise SettingsError(f"{what} can't be {name!r}")
    return JOBS[name]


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
    even: int = 0
    """1: a game's constant force in proportion, without stock's bend at half force (EV-392)."""

    def check(self) -> None:
        _whole("rotation", self.rotation, 90, 2600)
        for name in ("force", "spring", "damper", "smoothing"):
            _whole(name, getattr(self, name), 0, 100)
        _whole("even", self.even, 0, 1)


@dataclass(frozen=True)
class ScreenJobs:
    """What each control does while the wheel's screen has it."""

    previous: str = "up"
    next: str = "down"
    less: str = "left"
    more: str = "right"
    dial_less: str = "e2_left"
    dial_more: str = "e2_right"
    accept: str = "a"
    back: str = "b"


@dataclass(frozen=True)
class Way:
    """One way to open the wheel's screen, with its own set of controls."""

    opener: str = "none"
    jobs: ScreenJobs = field(default_factory=ScreenJobs)

    def encode(self, openers: tuple[str, ...]) -> bytes:
        numbers = [_control(self.opener, openers, "the control that opens the screen")]
        numbers += [_control(getattr(self.jobs, f.name), BUTTONS + DIALS, "a screen control") for f in fields(ScreenJobs)]
        used = [n for n in numbers if n]
        if len(used) != len(set(used)):
            raise SettingsError("one control can't do two things on the screen")
        return bytes(numbers)


@dataclass(frozen=True)
class Ways:
    """Long press, double press, and a toggle switch that is followed while it is on."""

    long: Way = Way("select")
    double: Way = Way()
    toggle: Way = Way()

    def encode(self) -> bytes:
        if self.long.opener != "none" and self.long.opener == self.double.opener:
            raise SettingsError("one control can't open the screen in two ways")
        return self.long.encode(BUTTONS) + self.double.encode(BUTTONS) + self.toggle.encode(TOGGLES)


@dataclass(frozen=True)
class Bind:
    """A control's own jobs. Without a long press, `press` acts at once and lasts until release."""

    control: str
    press: str = "none"
    long_press: str = "none"

    def encode(self, ways: Ways) -> bytes:
        if self.control == "none":
            raise SettingsError("a bind needs a control")
        out = bytes([_control(self.control, tuple(CONTROLS), "a bound control"),
                     _job(self.press, "a bind", usual=self.long_press != "none"), _job(self.long_press, "a long press")])
        if self.long_press != "none" and self.control not in BUTTONS:
            raise SettingsError("a dial or toggle switch has no long press")
        if self.long_press != "none" and self.control in (ways.long.opener, ways.double.opener):
            raise SettingsError(f"{self.control} opens the screen, so it can't have a long press")
        if self.control == ways.toggle.opener:
            raise SettingsError(f"{self.control} opens the screen, so it can't have a bind")
        return out


@dataclass(frozen=True)
class Settings:
    active: int = 0
    brightness: int = 100
    power_tap: str = "none"
    """What a tap on the power button does. \"none\" is how stock works. Holding it always switches off."""
    ways: Ways = field(default_factory=Ways)
    profiles: tuple[Profile, ...] = (Profile(),) * PROFILES
    binds: tuple[Bind, ...] = ()

    def check(self) -> "Settings":
        self.encode()
        return self

    def with_profile(self, number: int, **changes: int) -> "Settings":
        _whole("profile", number, 0, PROFILES - 1)
        changed = list(self.profiles)
        changed[number] = replace(changed[number], **changes)
        return replace(self, profiles=tuple(changed)).check()

    def encode(self) -> bytes:
        """The bytes for the wheel, after checking everything it would check."""
        _whole("active profile", self.active, 0, PROFILES - 1)
        _whole("brightness", self.brightness, 10, 100)
        if len(self.profiles) != PROFILES:
            raise SettingsError(f"there are always {PROFILES} profiles")
        if len(self.binds) > BINDS:
            raise SettingsError(f"there is room for {BINDS} binds")
        if len({bind.control for bind in self.binds}) != len(self.binds):
            raise SettingsError("a control can only have one bind")
        out = bytes([VERSION, self.active, self.brightness, _job(self.power_tap, "a tap on the power button")])
        out += self.ways.encode() + b"\0"
        for p in self.profiles:
            p.check()
            out += p.rotation.to_bytes(2, "little") + bytes([p.force, p.spring, p.damper, p.smoothing, p.even, 0])
        out += b"".join(bind.encode(self.ways) for bind in self.binds)
        return out.ljust(SIZE, b"\0")


def _name(names: dict[int, str], number: int, what: str) -> str:
    if number not in names:
        raise SettingsError(f"unknown {what} {number}")
    return names[number]


def decode(data: bytes) -> Settings:
    """Read the 112 bytes, refusing anything the wheel itself would refuse.

    Empty places between binds are dropped, so encoding again can give other bytes.
    """
    if len(data) != SIZE:
        raise SettingsError(f"expected {SIZE} bytes, got {len(data)}")
    if data[0] != VERSION:
        raise SettingsError(f"unknown settings version {data[0]}")
    controls = dict(enumerate(_CONTROL_NAMES))
    ways = []
    for at in (4, 13, 22):
        opener, *jobs = (_name(controls, n, "control") for n in data[at:at + 9])
        ways.append(Way(opener, ScreenJobs(*jobs)))
    if data[31] or any(data[i] for i in range(39, 64, 8)):
        raise SettingsError("reserved bytes must be zero")
    profiles = tuple(Profile(int.from_bytes(data[i:i + 2], "little"), *data[i + 2:i + 7]) for i in range(32, 64, 8))
    binds = []
    for i in range(64, SIZE, 3):
        control, press, long_press = data[i:i + 3]
        if control:
            binds.append(Bind(_name(controls, control, "control"), _name(_JOB_NAMES, press, "job"),
                              _name(_JOB_NAMES, long_press, "job")))
        elif press or long_press:
            raise SettingsError("a bind needs a control")
    return Settings(data[1], data[2], _name(_JOB_NAMES, data[3], "job"), Ways(*ways), profiles, tuple(binds)).check()


def to_dict(settings: Settings) -> dict:
    """Plain values for JSON: the app's messages and settings files."""
    settings.check()
    plain = asdict(settings)
    return {"version": VERSION, **plain, "profiles": list(plain["profiles"]), "binds": list(plain["binds"])}


def _exact(name: str, value: object, kind: type) -> dict:
    keys = {f.name for f in fields(kind)} | ({"version"} if kind is Settings else set())
    if not isinstance(value, dict) or set(value) != keys:
        raise SettingsError(f"{name} must have exactly: {', '.join(sorted(keys))}")
    return value


def _names(name: str, value: object, kind: type) -> dict:
    if not all(isinstance(v, str) for v in _exact(name, value, kind).values()):
        raise SettingsError(f"{name} must hold names")
    return value


def _way(name: str, value: object) -> Way:
    way = _exact(name, value, Way)
    if not isinstance(way["opener"], str):
        raise SettingsError(f"{name} must hold names")
    return Way(way["opener"], ScreenJobs(**_names("screen controls", way["jobs"], ScreenJobs)))


def from_dict(data: object) -> Settings:
    """The reverse of `to_dict`. Anything missing, extra or out of range is an error."""
    if isinstance(data, dict) and (type(data.get("version")) is not int or data["version"] != VERSION):
        raise SettingsError(f"unknown settings version {data.get('version')!r}")
    top = _exact("settings", data, Settings)
    if not isinstance(top["profiles"], list) or not isinstance(top["binds"], list):
        raise SettingsError("profiles and binds must be lists")
    ways = {name: _way(name, way) for name, way in _exact("ways", top["ways"], Ways).items()}
    return Settings(top["active"], top["brightness"], top["power_tap"], Ways(**ways),
                    tuple(Profile(**_exact("a profile", {"even": 0, **p} if isinstance(p, dict) else p, Profile)) for p in top["profiles"]),
                    tuple(Bind(**_names("a bind", b, Bind)) for b in top["binds"])).check()
