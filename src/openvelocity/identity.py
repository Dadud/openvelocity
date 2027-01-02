"""Is this a wheel that runs our firmware? Decision 0009. No device access: callers pass in what they saw.

Two steps, in this order:
1. `looks_like_ours` judges only what every device tells the computer when it is plugged in.
2. `recognise` then reads the identity report, and nothing may be written unless that fits too.
A wheel with stock firmware stops at step 1, so it never gets a question it doesn't know.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from . import settings

NAME = "OpenVelocity"
REPORT_ID, SIZE, FORMAT = 0x50, 33, 1   # with the report number
RACE_MAIN = 1
STOCK_VENDOR = 0x10F5
TEST_ID = (0x1209, 0x0001)
"""pid.codes' number for private testing. Other people's experiments use it too, so it proves nothing."""
PEDALS_ID = (0x1209, 0x0003)
"""Also for private testing. Not in USB_IDS, so nothing meant for the wheel ever finds the pedals."""
PEDALS = 3
USB_IDS = frozenset({TEST_ID})
"""Numbers of our own. The release number joins once we have one."""
STOCK_LOOK = (STOCK_VENDOR, 0x7077)
"""From 0.1.4 our test builds show the stock wheel's number, so that games know the wheel (decision 0018)."""


class NotOurs(Exception):
    """Not a wheel whose settings we may touch. The message is safe to show."""


@dataclass(frozen=True)
class Usb:
    """What a device shows when it is plugged in. Lengths include the report number."""

    vendor: int
    product: int
    release: int
    usage_page: int
    usage: int
    input_length: int
    output_length: int
    feature_length: int

    @staticmethod
    def from_caps(vendor: int, product: int, info: dict) -> "Usb | None":
        """From `query_caps` of hid_windows or hid_linux. None if the device couldn't be queried."""
        try:
            caps = info["caps"]
            return Usb(vendor, product, info["attributes"]["version_number"], int(caps["usage_page"].split()[0], 16),
                       int(caps["usage"], 16), *(caps[f"{kind}_report_byte_length"] for kind in ("input", "output", "feature")))
        except KeyError:
            return None


def looks_like_ours(usb: Usb) -> bool:
    """From what Windows tells without asking the wheel anything. Stock never gets a request because of this: its longest
    feature report has 5 bytes, ours has the settings, and its PC release numbers start at 1 where ours start at 0."""
    if (usb.usage_page, usb.usage, usb.input_length, usb.output_length) != (1, 4, 57, 64):
        return False
    if (usb.vendor, usb.product) == STOCK_LOOK:
        return usb.feature_length == 1 + settings.SIZE and usb.release < 0x0100
    return (usb.vendor, usb.product) in USB_IDS and usb.feature_length >= SIZE


def runs_stock(usb: Usb) -> bool:
    return usb.vendor == STOCK_VENDOR and not looks_like_ours(usb)


def release_version(bcd_device: int) -> str:
    """Our version from the USB release number: 0x0010 -> 0.1.0. Stock counts differently."""
    return f"{bcd_device >> 8:X}.{bcd_device >> 4 & 15:X}.{bcd_device & 15:X}"


@dataclass(frozen=True)
class Firmware:
    """What our firmware says about itself: struct identity in openfw/main/identity.h."""

    version: tuple[int, int, int]
    test_build: bool
    settings_format: int = settings.VERSION
    stock: int = 0x0192
    """The stock version it was compared with. The wheel's other chips should have that one."""
    board: int = RACE_MAIN

    def __str__(self) -> str:
        return f"{NAME} {'.'.join(map(str, self.version))}" + (" (test build)" if self.test_build else "")

    def encode(self) -> bytes:
        return (bytes([REPORT_ID]) + NAME.encode() + bytes([FORMAT, self.board, *self.version, self.test_build,
                self.settings_format]) + self.stock.to_bytes(2, "little")).ljust(SIZE, b"\0")


def decode(report: bytes | None) -> Firmware:
    """Read the identity report. Spare bytes are ignored, so a newer firmware can use them."""
    if not report or len(report) != SIZE or report[:13] != bytes([REPORT_ID]) + NAME.encode():
        raise NotOurs("This device uses our USB number but isn't a wheel with OpenVelocity.")
    if report[13] != FORMAT:
        raise NotOurs("This wheel's OpenVelocity is newer than this app. Update the app.")
    if report[18] > 1:
        raise NotOurs("This wheel's description of itself makes no sense.")
    return Firmware((report[15], report[16], report[17]), report[18] == 1, report[19],
                    int.from_bytes(report[20:22], "little"), report[14])


def game_force(report: bytes | None) -> dict | None:
    """What a game last asked for, from the end of our report (force_told in openfw/main/force.c). None before 0.1.4."""
    if not report or len(report) != SIZE or report[23] != 1:
        return None
    _, kind, axes, direction, _, gain, overall = report[23:30]
    return {"kind": kind, "axes": axes, "direction": round(direction * 360 / 255), "gain": round(gain / 2.55),
            "overall": round(overall / 2.55), "level": round(int.from_bytes(report[30:32], "little") / 100), "updates": report[32] * 4}


def recognise(usb: Usb, read: Callable[[], bytes | None]) -> Firmware:
    """The firmware of a wheel whose settings this app can change, or NotOurs.

    `read` gets the identity report. It isn't called unless `usb` already looks like ours.
    """
    if runs_stock(usb):
        raise NotOurs("This wheel runs the stock firmware. Use the stock Tuner for its settings.")
    if not looks_like_ours(usb):
        raise NotOurs("No wheel with OpenVelocity found.")
    firmware = decode(read())
    if release_version(usb.release) != ".".join(map(str, firmware.version)):
        raise NotOurs("This wheel gives two different versions, so its settings are left alone.")
    if firmware.board != RACE_MAIN:
        raise NotOurs("This OpenVelocity is for other hardware than this app knows.")
    if firmware.settings_format != settings.VERSION:
        older = firmware.settings_format < settings.VERSION
        raise NotOurs(f"This wheel runs {firmware}, whose settings this app can't change. "
                      + ("Update the wheel's firmware." if older else "Update the app."))
    return firmware


def recognise_pedals(usb: Usb, read: Callable[[], bytes | None]) -> Firmware:
    """The same for the pedals, which have a USB plug and a program of their own."""
    if ((usb.vendor, usb.product) != PEDALS_ID
            or (usb.usage_page, usb.usage, usb.input_length, usb.output_length, usb.feature_length) != (1, 4, 64, 64, SIZE)):
        raise NotOurs("No pedals with OpenVelocity found.")
    firmware = decode(read())
    if firmware.board != PEDALS or release_version(usb.release) != ".".join(map(str, firmware.version)):
        raise NotOurs("These pedals describe themselves in a way this app doesn't know.")
    return firmware
