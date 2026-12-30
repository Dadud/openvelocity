"""Read-only Windows HID access: find the wheel, query it, and read its input reports.

Windows only; import it lazily. Queries open the device with access 0. Reading opens it
with GENERIC_READ, so Windows itself refuses any output report on that handle. Device paths
contain identifiers and are masked before they are returned for display.
"""

from __future__ import annotations

import ctypes
import re
import time
from collections.abc import Iterator
from ctypes import wintypes

hid = ctypes.WinDLL("hid", use_last_error=True)
setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# Explicit prototypes — without these, 64-bit HDEVINFO/HANDLE values are
# truncated to 32-bit ints and later calls fail with ERROR_INVALID_HANDLE.
GENERIC_READ = 0x80000000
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
    return f"{msg} (winerror={ctypes.get_last_error()})"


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
                if ctypes.get_last_error() == 259:  # ERROR_NO_MORE_ITEMS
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


class _Overlapped(ctypes.Structure):
    _fields_ = [
        ("Internal", ctypes.c_size_t),
        ("InternalHigh", ctypes.c_size_t),
        ("Offset", wintypes.DWORD),
        ("OffsetHigh", wintypes.DWORD),
        ("hEvent", wintypes.HANDLE),
    ]


_OVP, _DWP = ctypes.POINTER(_Overlapped), ctypes.POINTER(wintypes.DWORD)
for _name, _result, _args in (
    ("CreateEventW", wintypes.HANDLE, [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]),
    ("ResetEvent", wintypes.BOOL, [wintypes.HANDLE]),
    ("ReadFile", wintypes.BOOL, [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, _DWP, _OVP]),
    ("GetOverlappedResultEx", wintypes.BOOL, [wintypes.HANDLE, _OVP, _DWP, wintypes.DWORD, wintypes.BOOL]),
    ("GetOverlappedResult", wintypes.BOOL, [wintypes.HANDLE, _OVP, _DWP, wintypes.BOOL]),
    ("CancelIoEx", wintypes.BOOL, [wintypes.HANDLE, _OVP]),
):
    _fn = getattr(kernel32, _name)
    _fn.restype, _fn.argtypes = _result, _args

FILE_FLAG_OVERLAPPED = 0x40000000
_ERROR_IO_PENDING, _WAIT_TIMEOUT, _ERROR_OPERATION_ABORTED = 997, 258, 995


def read_reports(path: str, size: int, timeout_ms: int = 1000) -> Iterator[tuple[float, bytes | None]]:
    """Yield (seconds since start, report) as reports arrive, or (seconds, None) on a timeout.

    Close the generator to release the device."""
    handle = kernel32.CreateFileW(
        path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, FILE_FLAG_OVERLAPPED, None
    )
    if handle == INVALID_HANDLE_VALUE:
        raise ctypes.WinError(ctypes.get_last_error())
    event = None
    try:
        event = kernel32.CreateEventW(None, True, False, None)
        if not event:
            raise ctypes.WinError(ctypes.get_last_error())
        start = time.monotonic()
        while True:
            report = _read_one(handle, event, size, timeout_ms)
            yield round(time.monotonic() - start, 6), report
    finally:
        if event:
            kernel32.CloseHandle(event)
        kernel32.CloseHandle(handle)


def _read_one(handle, event, size: int, timeout_ms: int) -> bytes | None:
    kernel32.ResetEvent(event)
    op = _Overlapped(hEvent=event)
    buf, done = ctypes.create_string_buffer(size), wintypes.DWORD()
    op_ref, done_ref = ctypes.byref(op), ctypes.byref(done)
    if kernel32.ReadFile(handle, buf, size, None, op_ref):
        error = 0
    else:
        error = ctypes.get_last_error()
        if error != _ERROR_IO_PENDING:
            raise ctypes.WinError(error)
    finished = False
    try:
        finished = bool(kernel32.GetOverlappedResultEx(handle, op_ref, done_ref, timeout_ms, False))
        error = 0 if finished else ctypes.get_last_error()
    finally:
        if not finished:
            # Drain the pending read before its buffers go away. It may complete meanwhile.
            kernel32.CancelIoEx(handle, op_ref)
            finished = bool(kernel32.GetOverlappedResult(handle, op_ref, done_ref, True))
            drain_error = 0 if finished else ctypes.get_last_error()
    if finished:
        return buf.raw[:done.value] or None
    if error == _WAIT_TIMEOUT and drain_error == _ERROR_OPERATION_ABORTED:
        return None
    raise ctypes.WinError(drain_error if error == _WAIT_TIMEOUT else error)
