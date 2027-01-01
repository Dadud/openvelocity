"""Find the connected wheel and read what it sends. Read-only on every path.

A thin layer over the platform code (hid_windows, hid_linux), so commands and tests don't
touch it.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass, field

from . import identity, race_reports

VENDOR_ID = 0x10F5
RACE_PID = 0x7077
# Product IDs the stock Tuner looks for (EV-077).
PRODUCT_MODES = {
    RACE_PID: "normal",
    0x7092: "ps5",
    0x7078: "boot",
    0x7093: "ps5-boot",
}


class WheelError(RuntimeError):
    """The wheel can't be found or read. The message is safe to show."""


@dataclass(frozen=True)
class Wheel:
    path: str = field(repr=False)  # contains identifiers; never print it
    product_id: int
    base_version: str              # from the USB device release number
    input_length: int
    program: str = "stock"         # or "OpenVelocity", judged without asking the wheel anything
    vendor_id: int = VENDOR_ID


def _platform():
    if sys.platform == "win32":
        from . import hid_windows

        return hid_windows
    if sys.platform.startswith("linux"):
        from . import hid_linux

        return hid_linux
    raise WheelError("reading the wheel needs Windows or Linux")


def usb_modes() -> list[str]:
    """Modes of every connected VelocityOne Race product ID, e.g. ["normal"]."""
    hid = _platform()
    return [mode for pid, mode in PRODUCT_MODES.items() if hid.hid_device_paths(VENDOR_ID, pid)]


def _open_wheels(hid) -> list[Wheel]:
    """Wheels that look like they run our firmware. Good enough to listen to, never to change settings."""
    found = []
    for vendor, product in sorted(identity.USB_IDS):
        for path in hid.hid_device_paths(vendor, product):
            seen = identity.Usb.from_caps(vendor, product, hid.query_caps(path))
            if seen and identity.looks_like_ours(seen):
                found.append(Wheel(path, product, identity.release_version(seen.release), seen.input_length,
                                   identity.NAME, vendor))
    return found


def find_wheel() -> Wheel:
    """The one connected PC/Xbox Race, with stock (normal mode) or our firmware. Opens it with query access only."""
    hid = _platform()
    found = []
    for path in hid.hid_device_paths(VENDOR_ID, RACE_PID):
        info = hid.query_caps(path)
        caps, attributes = info.get("caps", {}), info.get("attributes")
        joystick = caps.get("usage_page", "").startswith("0x0001") and caps.get("usage") == "0x0004"
        seen = identity.Usb.from_caps(VENDOR_ID, RACE_PID, info) if joystick and attributes else None
        if seen and identity.looks_like_ours(seen):
            found.append(Wheel(path, RACE_PID, identity.release_version(seen.release), seen.input_length, identity.NAME, VENDOR_ID))
        elif joystick and attributes:
            found.append(Wheel(path, RACE_PID, race_reports.release_version(attributes["version_number"]),
                               caps["input_report_byte_length"]))
    found += _open_wheels(hid)
    if len(found) != 1:
        raise WheelError("no VelocityOne Race found (USB 10F5:7077)" if not found else
                         f"found {len(found)} wheels; connect only one")
    if found[0].input_length not in (race_reports.SHORT_LENGTH, race_reports.FULL_LENGTH):
        raise WheelError(f"unknown input report length {found[0].input_length}; not reading it")
    return found[0]


def media_path(wheel: Wheel) -> str | None:
    """Where our firmware's media keys arrive when that isn't the wheel's own path, else None.

    Windows gives each top-level collection a path of its own, so the media keys (consumer
    page, report 0x4E) need a second reader. Linux delivers every report on one hidraw node,
    and stock has no media keys. Opened with query access only."""
    if wheel.program == "stock" or sys.platform != "win32":
        return None
    hid = _platform()
    found = []
    for path in hid.hid_device_paths(wheel.vendor_id, wheel.product_id):
        caps = hid.query_caps(path).get("caps", {})
        if (caps.get("usage_page", "").startswith("0x000C") and caps.get("usage") == "0x0001"
                and caps.get("input_report_byte_length") == race_reports.MEDIA_LENGTH):
            found.append(path)
    return found[0] if len(found) == 1 else None


def read_path(path: str, size: int, timeout_ms: int = 1000) -> Iterator[tuple[float, bytes | None]]:
    """Like `read_reports`, for another path of the same wheel, such as `media_path`."""
    hid = _platform()
    try:
        with closing(hid.read_reports(path, size, timeout_ms)) as reports:
            yield from reports
    except OSError as exc:
        raise WheelError(f"reading the wheel failed: {exc.strerror or 'I/O error'}") from exc


def read_reports(wheel: Wheel, timeout_ms: int = 1000) -> Iterator[tuple[float, bytes | None]]:
    """Yield (seconds, report) for each input report, or (seconds, None) on each timeout."""
    yield from read_path(wheel.path, wheel.input_length, timeout_ms)


def read_state(wheel: Wheel, wait_s: float = 4.0) -> race_reports.DeviceState | None:
    """Wait for the next device-state heartbeat (about every 2.9 s), or return None."""
    with closing(read_reports(wheel, timeout_ms=250)) as reports:
        for elapsed, report in reports:
            state = race_reports.decode_state(report) if report else None
            if state or elapsed >= wait_s:
                return state
    return None
