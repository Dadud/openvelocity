#!/usr/bin/env python3
"""Read HID report caps for VelocityOne interfaces — read-only, no reports sent.

Opens each HID device path with access 0 (query rights only) and asks the
Windows HID stack for: HID attributes and HIDP_CAPS (usage page/usage, report
byte lengths, button/value/data-index counts). This never writes to the device
and never sends input/output/feature reports.

Device paths contain serials: they are masked before printing.

Usage: python tools/hid-inspector/read_caps.py [--vid 10f5] [--pid 7077] [--json OUT]
"""

import argparse
import ctypes
import json
import sys
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from openvelocity.hid_windows import (  # noqa: E402
    _HIDP_STATUS_SUCCESS, _USAGE_PAGES, FILE_SHARE_READ, FILE_SHARE_WRITE, HIDP_CAPS, HidD_FreePreparsedData,
    HidD_GetPreparsedData, HidP_GetCaps, INVALID_HANDLE_VALUE, OPEN_EXISTING, _err, hid, hid_device_paths,
    kernel32, mask_path, query_caps,
)

VID_DEFAULT = 0x10F5
PID_DEFAULT = 0x7077

# hidport.h: IOCTL_HID_GET_REPORT_DESCRIPTOR = HID_CTL_CODE(1)
# = CTL_CODE(FILE_DEVICE_KEYBOARD, 1, METHOD_NEITHER, FILE_ANY_ACCESS) = 0x001B0007
IOCTL_HID_GET_REPORT_DESCRIPTOR = 0x001B0007
kernel32.DeviceIoControl.restype = wintypes.BOOL
kernel32.DeviceIoControl.argtypes = [
    ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
    ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
]

def walk_descriptor_items(data: bytes) -> dict:
    """Minimal item-level walk: collect report IDs (global tag 8) and usage
    pages (global tag 0). Item framing: byte0 low 2 bits = operand size code,
    bits 2-3 = type (0 main, 1 global, 2 local)."""
    report_ids, usage_pages = [], []
    i, n = 0, len(data)
    while i < n:
        b = data[i]
        size = (0, 1, 2, 4)[b & 0x3]
        kind = (b >> 2) & 0x3
        tag = b >> 4
        if i + 1 + size > n:
            break
        if kind == 1:  # global
            if tag == 8 and size >= 1 and data[i + 1] not in report_ids:
                report_ids.append(data[i + 1])
            elif tag == 0 and size == 1 and data[i + 1] not in usage_pages:
                usage_pages.append(data[i + 1])
        i += 1 + size
    return {
        "report_ids": report_ids or None,
        "usage_pages": [f"0x{u:02X}" + (f" ({_USAGE_PAGES.get(u, '?')})") for u in usage_pages],
    }


def read_descriptor(path: str, buf_size: int = 8192) -> dict:
    """Fetch the raw HID report descriptor via IOCTL (query-only, no reports sent)."""
    handle = kernel32.CreateFileW(
        path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None
    )
    if handle == INVALID_HANDLE_VALUE:
        return {"error": _err("CreateFileW (access 0)")}
    try:
        buf = ctypes.create_string_buffer(buf_size)
        returned = wintypes.DWORD(0)
        ok = kernel32.DeviceIoControl(
            handle, IOCTL_HID_GET_REPORT_DESCRIPTOR, None, 0,
            buf, buf_size, ctypes.byref(returned), None,
        )
        if not ok:
            return {"error": _err("DeviceIoControl(GET_REPORT_DESCRIPTOR)")}
        data = buf.raw[: returned.value]
        return {
            "size": returned.value,
            "descriptor_hex": data.hex(" "),
            **walk_descriptor_items(data),
        }
    finally:
        kernel32.CloseHandle(handle)


# hidclass.h: IOCTL_HID_GET_COLLECTION_DESCRIPTOR = HID_CTL_CODE(100)
# = CTL_CODE(FILE_DEVICE_KEYBOARD, 100, METHOD_NEITHER, FILE_ANY_ACCESS) = 0x001B0193
# (user-mode: returns the PREPARSED data blob — the raw port descriptor IOCTLs
#  from hidport.h are kernel-only and fail with ERROR_INVALID_FUNCTION here)
IOCTL_HID_GET_COLLECTION_DESCRIPTOR = 0x001B0193


def read_preparsed_blob(path: str, max_size: int = 65536) -> dict:
    """Dump the preparsed-data blob (user-mode representation of the descriptor)."""
    handle = kernel32.CreateFileW(
        path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None
    )
    if handle == INVALID_HANDLE_VALUE:
        return {"error": _err("CreateFileW (access 0)")}
    try:
        buf = ctypes.create_string_buffer(max_size)
        returned = wintypes.DWORD(0)
        # METHOD_NEITHER: driver writes the blob into the out buffer directly
        ok = kernel32.DeviceIoControl(
            handle, IOCTL_HID_GET_COLLECTION_DESCRIPTOR, None, 0,
            buf, max_size, ctypes.byref(returned), None,
        )
        if not ok:
            return {"error": _err("DeviceIoControl(GET_COLLECTION_DESCRIPTOR)")}
        blob = buf.raw[: returned.value]
        if not blob:
            return {"error": "preparsed blob empty"}
        return {
            "preparsed_size": len(blob),
            "preparsed_sha256": __import__("hashlib").sha256(blob).hexdigest(),
            "preparsed_head_hex": blob[:64].hex(" "),
            "note": "blob itself kept locally only (generated/), not committed",
        }
    finally:
        kernel32.CloseHandle(handle)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--vid", default=f"{VID_DEFAULT:04x}")
    ap.add_argument("--pid", default=f"{PID_DEFAULT:04x}")
    ap.add_argument("--json", default=None)
    args = ap.parse_args()

    paths = hid_device_paths(int(args.vid, 16), int(args.pid, 16))
    results = [query_caps(p) for p in paths]
    ok = [r for r in results if "error" not in r]
    text = json.dumps(results, indent=2)
    if args.json:
        open(args.json, "w", encoding="utf-8").write(text)
        print(f"wrote {args.json}")
    print(text)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
