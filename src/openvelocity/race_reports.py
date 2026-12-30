"""Decode VelocityOne Race input reports. Pure parsing: no device access, no output reports.

Layouts come from static analysis of the stock Tuner and the archived HID descriptor
(docs/protocol/tuner-report-layouts.md, EV-074, EV-075). Offsets include the report ID.
Steering, pedals, paddles and most rim controls are confirmed on hardware (EV-079 to EV-082).
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

CONTROLS_ID = 0x01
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


def release_version(bcd_device: int) -> str:
    """USB bcdDevice as the Tuner shows it: 0x0192 -> 1.92 (EV-073)."""
    return f"{bcd_device >> 8:X}.{bcd_device & 0xFF:02X}"
