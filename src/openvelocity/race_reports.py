"""Decode VelocityOne Race input reports. Pure parsing: no device access, no output reports.

Layouts come from static analysis of the stock Tuner and the archived HID descriptor
(docs/protocol/tuner-report-layouts.md, EV-074, EV-075). Offsets include the report ID.
Steering, pedals, paddles and most rim controls are confirmed on hardware (EV-079 to EV-082).
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

from . import settings as _settings

CONTROLS_ID = 0x01
MEDIA_ID = 0x4E         # our firmware only: media keys, in a collection of their own
MEDIA_LENGTH = 2
MESSAGE_ID = 0x67
FULL_LENGTH = 57        # PC/Xbox report 0x01
SHORT_LENGTH = 48       # PS5 variant, without the last nine bytes (EV-053)
_STATE_LENGTH = 29

# Fields the HID descriptor declares: name -> (offset, signed)
AXES = {
    "steering": (1, True), "y": (3, True), "z": (5, False), "throttle": (7, False),
    "brake": (9, False), "clutch": (11, False), "slider": (13, False),
}
# Analog paddles sit in bytes the descriptor marks constant; only the Tuner names them.
PADDLES = {"left_paddle": 21, "right_paddle": 23}
DIALS = {"map": 54, "ers": 55, "tc": 56}
HAT = ("up", "up-right", "right", "down-right", "down", "down-left", "left", "up-left")

# A button's number is byte * 8 + bit. Ranges: two declared by the descriptor, one Tuner-only.
_BUTTON_RANGES = ((128, 164), (296, 384), (392, 432))


def _names(start: int, text: str) -> dict[int, str]:
    return {start + i: name for i, name in enumerate(text.split())}


BUTTONS = {
    # Bits 128-131 and 134-143 repeat rim controls that also have a number in 392-405 (EV-081, EV-082).
    **_names(128, "A B X Y GEAR_DOWN GEAR_UP LSB RSB LT RT RS1- RS1+ RS2- RS2+ E1- E1+"),
    **_names(144, "GUIDE VIEW SHARE MENU T1 T2 T3 T4 T5 B1 B2 B3 B4 D1- D1+ D2- D2+ D3- D3+ ENGINE"),
    **_names(305, "GEAR_1 GEAR_2 GEAR_3 GEAR_4 GEAR_5 GEAR_6 GEAR_7 GEAR_R GEAR_PLUS GEAR_MINUS"),
    **_names(392, "RS1- RS1+ RS2- RS2+ E1- E1+ LSB RSB LT RT A B X Y"),
    **_names(406, "RADIO N PC PL OT BB- BB+ OK DRS TALK UP1 DOWN1 LEFT1 RIGHT1 UP2 DOWN2 LEFT2 RIGHT2"),
    **_names(424, "BBAL- BBAL+ DIFF- DIFF+ F1_B1 BACK SELECT"),
}


@dataclass(frozen=True)
class Controls:
    raw: dict[str, int]
    scaled: dict[str, float]      # signed axes -1..1, others 0..1
    hat: str | None
    buttons: tuple[int, ...]      # button numbers, lowest first
    dials: dict[str, int] | None  # None on the short report

    @property
    def button_names(self) -> list[str]:
        """Names of pressed buttons, each once even when the wheel reports it in two places."""
        return list(dict.fromkeys(button_name(n) for n in self.buttons))


def button_name(number: int) -> str:
    """The Tuner's name, or the number for a bit it doesn't name."""
    return BUTTONS.get(number, f"#{number}")


# Our firmware's game button n is button usage n of report 0x01 (openfw/main/usb.c): buttons 1 to 36
# fill bits 128 to 163, buttons 37 to 124 start at bit 296. Stock gives no name to the spare buttons' bits.
def open_button_bit(button: int) -> int:
    """The bit of report 0x01 that holds game button `button` (1 to 124) of our firmware."""
    if not 1 <= button <= _settings.GAME_BUTTONS:
        raise ValueError(f"no game button {button}")
    return 127 + button if button <= 36 else 259 + button


_OPEN_NAMES = {open_button_bit(int(job[7:])): f"SPARE{i}" for i, job in enumerate(_settings.SPARE_BUTTONS, 1)}
_OPEN_NAMES |= _names(297, "E2- E2+")  # stock never reports this dial (openfw/main/main.c, report_build)


def open_button_names(controls: "Controls") -> list[str]:
    """Like `Controls.button_names`, for a wheel running our firmware: its spare buttons and E2 get names."""
    return list(dict.fromkeys(_OPEN_NAMES.get(n) or button_name(n) for n in controls.buttons))


# Bit order of report 0x4E: openfw/main/controls.h, FIRST_MEDIA in bit 0.
MEDIA_KEYS = tuple(sorted(_settings.MEDIA, key=_settings.MEDIA.__getitem__))


def decode_media(report: bytes) -> tuple[str, ...] | None:
    """Media keys held, from our firmware's report 0x4E, or None for anything else.

    A report with its two unused bits set is not one we understand, so it is None too."""
    if len(report) != MEDIA_LENGTH or report[0] != MEDIA_ID or report[1] >> len(MEDIA_KEYS):
        return None
    return tuple(name for bit, name in enumerate(MEDIA_KEYS) if report[1] >> bit & 1)


def decode_controls(report: bytes) -> Controls | None:
    """Decode report 0x01, or return None for another report or an unknown length."""
    if len(report) not in (SHORT_LENGTH, FULL_LENGTH) or report[0] != CONTROLS_ID:
        return None
    raw, scaled = {}, {}
    for name, (offset, signed) in AXES.items():
        value = struct.unpack_from("<h" if signed else "<H", report, offset)[0]
        raw[name] = value
        scaled[name] = max(-1.0, value / 32767) if signed else value / 65535
    for name, offset in PADDLES.items():
        raw[name] = struct.unpack_from("<H", report, offset)[0]
        scaled[name] = raw[name] / 65535
    hat = report[15]
    pressed = tuple(
        n for start, end in _BUTTON_RANGES for n in range(start, end)
        if n // 8 < len(report) and report[n // 8] >> (n % 8) & 1
    )
    dials = {k: report[o] for k, o in DIALS.items()} if len(report) == FULL_LENGTH else None
    return Controls(raw, scaled, HAT[hat - 1] if 1 <= hat <= 8 else None, pressed, dials)


@dataclass(frozen=True)
class DeviceState:
    """Message 67 81 01, which is also the idle heartbeat."""

    base_version: str             # inferred: the Tuner doesn't read it from here
    display_version: str | None   # None unless UI state is 1
    pedals_version: str | None    # inferred from a second unpacker in the Tuner
    shifter_version: str | None   # inferred, as above
    active_slot: int
    wheel_model: int
    ui_state: int


def _version(minor: int, major: int) -> str | None:
    return f"{major}.{minor:02d}" if major or minor else None


def decode_state(report: bytes) -> DeviceState | None:
    """Decode a device-state message, or return None for anything else."""
    if len(report) < _STATE_LENGTH or report[:3] != b"\x67\x81\x01":
        return None
    display = int.from_bytes(report[18:20], "little")
    return DeviceState(
        base_version=_version(report[3], report[4]) or "0.00",
        display_version=f"{display // 100}.{display % 100:02d}" if report[22] == 1 else None,
        pedals_version=_version(report[23], report[24]),
        shifter_version=_version(report[25], report[26]),
        active_slot=report[17], wheel_model=report[14], ui_state=report[22],
    )


# Settings page of a profile message (67 81 e0 <slot> 01): name -> byte. Names come from the
# Tuner (EV-078); only game_volume has been seen to change on hardware (EV-082, EV-087).
SETTINGS = {
    "tuning": 7, "tuning_custom": 8, "strength": 9, "strength_custom": 10, "spring": 11,
    "spring_custom": 12, "damping": 13, "damping_custom": 14, "output_style": 15,
    "rpm_indicator": 16, "game_volume": 35, "chat_mix": 36, "mic_monitoring": 37, "mic_mute": 38,
    "eq": 40, "clutch_deadzone": 41, "brake_deadzone": 42, "throttle_deadzone": 43,
    "clutch_sensitivity": 44, "brake_sensitivity": 45, "throttle_sensitivity": 46,
    "clutch_bite_point": 49, "screen_brightness": 51, "screen_timeout": 52, "wheel_deadzone": 53,
    "telemetry_unit": 54,
}


def decode_settings(report: bytes) -> tuple[int, dict[str, int]] | None:
    """(profile slot, raw settings) from a settings page, or None for anything else."""
    if len(report) < 55 or report[:3] != b"\x67\x81\xe0" or report[4] != 1:
        return None
    values = {"rotation": int.from_bytes(report[5:7], "little")}
    return report[3], values | {name: report[offset] for name, offset in SETTINGS.items()}


def release_version(bcd_device: int) -> str:
    """USB bcdDevice as the Tuner shows it: 0x0192 -> 1.92 (EV-073)."""
    return f"{bcd_device >> 8:X}.{bcd_device & 0xFF:02X}"
