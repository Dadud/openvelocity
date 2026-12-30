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
import re
import sys
from ctypes import wintypes

VID_DEFAULT = 0x10F5
PID_DEFAULT = 0x7077

hid = ctypes.WinDLL("hid")
setupapi = ctypes.WinDLL("setupapi")
kernel32 = ctypes.WinDLL("kernel32")

# Explicit prototypes — without these, 64-bit HDEVINFO/HANDLE values are
# truncated to 32-bit ints and later calls fail with ERROR_INVALID_HANDLE.
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
OPEN_EXISTING = 3
FILE_SHARE_READ = 1
FILE_SHARE_WRITE = 2
DIGCF_PRESENT = 0x2
DIGCF_DEVICEINTERFACE = 0x10
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

HidD_GetHidGuid = hid.HidD_GetHidGuid
HidD_GetPreparsedData = hid.HidD_GetPreparsedData
HidD_FreePreparsedData = hid.HidD_FreePreparsedData
HidD_GetAttributes = hid.HidD_GetAttributes
HidP_GetCaps = hid.HidP_GetCaps


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_ulong),
        ("Data2", ctypes.c_ushort),
        ("Data3", ctypes.c_ushort),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("InterfaceClassGuid", GUID),
        ("Flags", wintypes.DWORD),
        ("Reserved", ctypes.POINTER(ctypes.c_ulong)),
    ]


class SP_DEVICE_INTERFACE_DETAIL_DATA_W(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("DevicePath", ctypes.c_wchar * 1)]


class HID_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("Size", wintypes.ULONG),
        ("VendorID", wintypes.USHORT),
        ("ProductID", wintypes.USHORT),
        ("VersionNumber", wintypes.USHORT),
        ("Reserved1", ctypes.c_ubyte * 22),
    ]


# USER-MODE HIDP_CAPS from shared/hidpi.h — all USHORT, Usage BEFORE UsagePage,
# 64 bytes total. (The kernel-mode hidp.h layout with ULONG fields is a
# DIFFERENT struct and smashes this buffer if you use it.)
class HIDP_CAPS(ctypes.Structure):
    _fields_ = [
        ("Usage", wintypes.USHORT),
        ("UsagePage", wintypes.USHORT),
        ("InputReportByteLength", wintypes.USHORT),
        ("OutputReportByteLength", wintypes.USHORT),
        ("FeatureReportByteLength", wintypes.USHORT),
        ("Reserved", wintypes.USHORT * 17),
        ("NumberLinkCollectionNodes", wintypes.USHORT),
        ("NumberInputButtonCaps", wintypes.USHORT),
        ("NumberInputValueCaps", wintypes.USHORT),
        ("NumberInputDataIndices", wintypes.USHORT),
        ("NumberOutputButtonCaps", wintypes.USHORT),
        ("NumberOutputValueCaps", wintypes.USHORT),
        ("NumberOutputDataIndices", wintypes.USHORT),
        ("NumberFeatureButtonCaps", wintypes.USHORT),
        ("NumberFeatureValueCaps", wintypes.USHORT),
        ("NumberFeatureDataIndices", wintypes.USHORT),
    ]


# Explicit prototypes — without these, 64-bit HDEVINFO/HANDLE values are
# truncated to 32-bit ints and later calls fail with ERROR_INVALID_HANDLE.
setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
setupapi.SetupDiGetClassDevsW.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD
]
setupapi.SetupDiEnumDeviceInterfaces.restype = wintypes.BOOL
setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
    ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
]
setupapi.SetupDiGetDeviceInterfaceDetailW.restype = wintypes.BOOL
setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
    ctypes.c_void_p, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
    ctypes.POINTER(SP_DEVICE_INTERFACE_DETAIL_DATA_W), wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
]
setupapi.SetupDiDestroyDeviceInfoList.restype = wintypes.BOOL
setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
kernel32.CreateFileW.restype = ctypes.c_void_p
kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
    wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
]
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = [ctypes.c_void_p]

HidD_GetHidGuid.restype = None
HidD_GetHidGuid.argtypes = [ctypes.POINTER(GUID)]
HidD_GetPreparsedData.restype = wintypes.BOOL
HidD_GetPreparsedData.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
HidD_FreePreparsedData.restype = wintypes.BOOL
HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
HidD_GetAttributes.restype = wintypes.BOOL
HidD_GetAttributes.argtypes = [ctypes.c_void_p, ctypes.POINTER(HID_ATTRIBUTES)]
HidP_GetCaps.restype = wintypes.ULONG  # NTSTATUS
HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(HIDP_CAPS)]
_HIDP_STATUS_SUCCESS = 0x00110000


# hidport.h: IOCTL_HID_GET_REPORT_DESCRIPTOR = HID_CTL_CODE(1)
# = CTL_CODE(FILE_DEVICE_KEYBOARD, 1, METHOD_NEITHER, FILE_ANY_ACCESS) = 0x001B0007
IOCTL_HID_GET_REPORT_DESCRIPTOR = 0x001B0007
kernel32.DeviceIoControl.restype = wintypes.BOOL
kernel32.DeviceIoControl.argtypes = [
    ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
    ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
]

_USAGE_PAGES = {
    0x01: "Generic Desktop",
    0x02: "Simulation",
    0x03: "VR Controls",
    0x04: "Sport",
    0x05: "Game Controls",
    0x08: "Telephony",
    0x09: "Keyboard",
    0x0C: "Consumer",
    0x0F: "PID (Force Feedback)",
}


def mask_path(path: str) -> str:
    return re.sub(r"(?i)(vid_[0-9a-f]{4}&pid_[0-9a-f]{4}(?:&mi_\d+)?\\)([^&#]+)(@?)",
                  lambda m: m.group(1) + m.group(2)[:3] + "…" + (m.group(2)[-4:] if len(m.group(2)) > 8 else "***") + m.group(3),
                  path)


def _err(msg: str) -> str:
    return f"{msg} (winerror={ctypes.GetLastError()})"


def hid_device_paths(vid: int, pid: int) -> list[str]:
    guid = GUID()
    HidD_GetHidGuid(ctypes.byref(guid))
    hset = setupapi.SetupDiGetClassDevsW(
        ctypes.byref(guid), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE
    )
    if hset == INVALID_HANDLE_VALUE:
        raise OSError(_err("SetupDiGetClassDevsW"))
    paths: list[str] = []
    try:
        idx = 0
        while True:
            ifd = SP_DEVICE_INTERFACE_DATA()
            ifd.cbSize = ctypes.sizeof(ifd)
            if not setupapi.SetupDiEnumDeviceInterfaces(hset, None, ctypes.byref(guid), idx, ctypes.byref(ifd)):
                if ctypes.GetLastError() == 259:  # ERROR_NO_MORE_ITEMS
                    break
                idx += 1
                continue
            need = wintypes.DWORD(0)
            setupapi.SetupDiGetDeviceInterfaceDetailW(hset, ctypes.byref(ifd), None, 0, ctypes.byref(need), None)
            buf = ctypes.create_string_buffer(need.value)
            detail = ctypes.cast(buf, ctypes.POINTER(SP_DEVICE_INTERFACE_DETAIL_DATA_W))
            detail.contents.cbSize = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            if not setupapi.SetupDiGetDeviceInterfaceDetailW(
                hset, ctypes.byref(ifd), detail, need.value, None, None
            ):
                idx += 1
                continue
            path = ctypes.wstring_at(ctypes.addressof(detail.contents) + 4)
            if f"vid_{vid:04x}" in path.lower() and f"pid_{pid:04x}" in path.lower():
                paths.append(path)
            idx += 1
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(hset)
    return paths


def query_caps(path: str) -> dict:
    handle = kernel32.CreateFileW(
        path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None
    )
    if handle == INVALID_HANDLE_VALUE:
        return {"error": _err("CreateFileW (access 0)")}
    out: dict = {"path_masked": mask_path(path)}
    try:
        attrs = HID_ATTRIBUTES()
        attrs.Size = ctypes.sizeof(attrs)
        if HidD_GetAttributes(handle, ctypes.byref(attrs)):
            out["attributes"] = {
                "vendor_id": f"0x{attrs.VendorID:04X}",
                "product_id": f"0x{attrs.ProductID:04X}",
                "version_number": attrs.VersionNumber,
            }
        preparsed = ctypes.c_void_p()
        if HidD_GetPreparsedData(handle, ctypes.byref(preparsed)) and preparsed.value:
            caps = HIDP_CAPS()
            if HidP_GetCaps(preparsed, ctypes.byref(caps)) == _HIDP_STATUS_SUCCESS:
                out["caps"] = {
                    "usage_page": f"0x{caps.UsagePage:04X}"
                    + (f" ({_USAGE_PAGES.get(caps.UsagePage, '?')})"),
                    "usage": f"0x{caps.Usage:04X}",
                    "input_report_byte_length": caps.InputReportByteLength,
                    "output_report_byte_length": caps.OutputReportByteLength,
                    "feature_report_byte_length": caps.FeatureReportByteLength,
                    "input_button_caps": caps.NumberInputButtonCaps,
                    "input_value_caps": caps.NumberInputValueCaps,
                    "input_data_indices": caps.NumberInputDataIndices,
                    "output_button_caps": caps.NumberOutputButtonCaps,
                    "output_value_caps": caps.NumberOutputValueCaps,
                    "output_data_indices": caps.NumberOutputDataIndices,
                    "feature_button_caps": caps.NumberFeatureButtonCaps,
                    "feature_value_caps": caps.NumberFeatureValueCaps,
                    "feature_data_indices": caps.NumberFeatureDataIndices,
                    "link_collection_nodes": caps.NumberLinkCollectionNodes,
                }
            HidD_FreePreparsedData(preparsed)
        return out
    finally:
        kernel32.CloseHandle(handle)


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
