"""Read-only Linux hidraw access, with the same functions as hid_windows.

Device facts come from sysfs without opening the device. Reading opens /dev/hidrawN with
O_RDONLY, so the kernel refuses writes on that descriptor. Not yet run on a real wheel.
"""

from __future__ import annotations

import os
import re
import select
import time
from collections.abc import Iterator
from pathlib import Path

SYSFS = Path("/sys/class/hidraw")
DEV = Path("/dev")


def _nodes(vid: int, pid: int | None) -> list[Path]:
    """sysfs hidraw entries for one vendor (and product), in name order."""
    found = []
    for node in sorted(SYSFS.glob("hidraw*"), key=lambda p: (len(p.name), p.name)):
        try:
            uevent = (node / "device" / "uevent").read_text(encoding="ascii", errors="replace")
        except OSError:
            continue
        m = re.search(r"^HID_ID=[0-9A-F]+:([0-9A-F]{8}):([0-9A-F]{8})$", uevent, re.MULTILINE | re.IGNORECASE)
        if m and int(m.group(1), 16) == vid and pid in (None, int(m.group(2), 16)):
            found.append(node)
    return found


def hid_device_paths(vid: int, pid: int) -> list[str]:
    return [str(DEV / node.name) for node in _nodes(vid, pid)]


def parse_descriptor(data: bytes) -> dict:
    """Top-level usage and the longest report of each kind, in bytes including the report ID (0: none)."""
    state, stack, bits = {}, [], {8: {}, 9: {}, 11: {}}  # by item tag: input, output, feature
    usage, top, depth, pos = None, None, 0, 0
    while pos < len(data):
        prefix = data[pos]
        size = (0, 1, 2, 4)[prefix & 3]
        if prefix == 0xFE or pos + 1 + size > len(data):
            raise ValueError("unsupported or truncated HID descriptor")
        value = int.from_bytes(data[pos + 1:pos + 1 + size], "little")
        kind, tag = prefix >> 2 & 3, prefix >> 4
        pos += 1 + size
        if kind == 1:
            if tag == 10:
                stack.append(state.copy())
            elif tag == 11:
                if not stack:
                    raise ValueError("unbalanced HID descriptor")
                state = stack.pop()
            else:
                state[tag] = value
        elif kind == 2:
            if tag == 0 and usage is None:
                usage = value
        elif kind == 0:
            if tag == 10:
                if depth == 0 and top is None:
                    top = (state.get(0, 0), usage or 0)
                depth += 1
            elif tag == 12:
                depth -= 1
            elif tag in bits:
                report = state.get(8, 0)
                bits[tag][report] = bits[tag].get(report, 0) + state.get(7, 0) * state.get(9, 0)
            usage = None
    if top is None:
        raise ValueError("HID descriptor has no collection")
    longest = {tag: max(((n + 7) // 8 + 1 for n in sizes.values()), default=0) for tag, sizes in bits.items()}
    return {"usage_page": top[0], "usage": top[1], "input_length": longest[8], "output_length": longest[9],
            "feature_length": longest[11]}


def query_caps(path: str) -> dict:
    """Attributes and capabilities from sysfs, in the shape hid_windows returns."""
    device = SYSFS / Path(path).name / "device"
    try:
        descriptor = parse_descriptor((device / "report_descriptor").read_bytes())
        # device -> .../<usb device>/<interface>/<hid device>
        release = (device.resolve().parent.parent / "bcdDevice").read_text(encoding="ascii").strip()
        return {
            "attributes": {"version_number": int(release, 16)},
            "caps": {"usage_page": f"0x{descriptor['usage_page']:04X}", "usage": f"0x{descriptor['usage']:04X}",
                     "input_report_byte_length": descriptor["input_length"],
                     "output_report_byte_length": descriptor["output_length"],
                     "feature_report_byte_length": descriptor["feature_length"]},
        }
    except (OSError, ValueError) as exc:
        return {"error": f"cannot query device: {type(exc).__name__}"}


def enumerate_devices(vid: int) -> list[dict]:
    """Device records in the shape devices.parse_pnp_json returns. Never reads the serial."""
    records = []
    for node in _nodes(vid, None):
        uevent = (node / "device" / "uevent").read_text(encoding="ascii", errors="replace")
        product = re.search(r"^HID_ID=\w+:\w+:(\w{8})$", uevent, re.MULTILINE).group(1)
        name = re.search(r"^HID_NAME=(.*)$", uevent, re.MULTILINE)
        interface = re.search(r":\d+\.(\d+)$", (node / "device").resolve().parent.name)
        records.append({
            "status": "OK", "class": "hidraw", "friendly_name": name.group(1) if name else None,
            "instance_id": node.name,
            "usb": {"vid": f"{vid:04X}", "pid": product[-4:].upper(),
                    "interface": int(interface.group(1)) if interface else None, "serial_masked": "***"},
        })
    return records


def read_reports(path: str, size: int, timeout_ms: int = 1000) -> Iterator[tuple[float, bytes | None]]:
    """Yield (seconds since start, report) as reports arrive, or (seconds, None) on a timeout."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    except PermissionError as exc:
        raise PermissionError(exc.errno, "no permission; see the README's Linux section") from exc
    try:
        start = time.monotonic()
        while True:
            report = None
            if select.select([fd], [], [], timeout_ms / 1000)[0]:
                try:
                    report = os.read(fd, size)
                except BlockingIOError:
                    pass
                else:
                    if not report:
                        raise OSError("the wheel was disconnected")
            yield round(time.monotonic() - start, 6), report
    finally:
        os.close(fd)
