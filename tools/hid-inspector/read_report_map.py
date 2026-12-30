#!/usr/bin/env python3
"""Inspect cached Windows HID report capabilities; no report I/O."""
import ctypes as c
import hashlib
import json
import struct
from ctypes import wintypes as w

import read_caps as api

# Both SDK 10.0.26100.0 hidpi.h cap records are 72 bytes, with a UINT16
# usage page and an 8-bit report ID at the start. Ignore reserved fields.
RECORD_BYTES = 72


def read_map(path):
    handle = api.kernel32.CreateFileW(path, 0, 3, None, 3, 0, None)
    if handle in (None, api.INVALID_HANDLE_VALUE):
        raise OSError('Could not open HID collection for metadata access')
    try:
        prep = c.c_void_p()
        if not api.HidD_GetPreparsedData(handle, c.byref(prep)):
            raise OSError('HidD_GetPreparsedData failed')
        try:
            caps = api.HIDP_CAPS()
            if api.HidP_GetCaps(prep, c.byref(caps)) != api._HIDP_STATUS_SUCCESS:
                raise OSError('HidP_GetCaps failed')
            if (caps.UsagePage, caps.Usage) != (1, 4):
                return None
            result = {}
            for direction, name in enumerate(('Input', 'Output', 'Feature')):
                groups = {}
                for kind in ('Button', 'Value'):
                    count = getattr(caps, f'Number{name}{kind}Caps')
                    if not count:
                        continue
                    if count > 4096:
                        raise ValueError('Unexpected capability count')
                    buf = c.create_string_buffer(count * RECORD_BYTES)
                    length = w.USHORT(count)
                    fn = getattr(api.hid, f'HidP_Get{kind}Caps')
                    fn.argtypes = [c.c_int, c.c_void_p, c.POINTER(w.USHORT), c.c_void_p]
                    fn.restype = w.ULONG
                    status = fn(direction, buf, c.byref(length), prep)
                    if status != api._HIDP_STATUS_SUCCESS or length.value > count:
                        raise OSError(f'HidP_Get{kind}Caps({name}): 0x{status:08x}')
                    for i in range(length.value):
                        page, rid = struct.unpack_from('<HB', buf, i * RECORD_BYTES)
                        groups.setdefault(f'0x{rid:02x}', set()).add(f'0x{page:04x}')
                result[name.lower()] = {rid: sorted(pages) for rid, pages in sorted(groups.items())}
            return result
        finally:
            api.HidD_FreePreparsedData(prep)
    finally:
        api.kernel32.CloseHandle(handle)


def main():
    results = [m for p in api.hid_device_paths(0x10F5, 0x7077) if (m := read_map(p)) is not None]
    if len(results) != 1:
        raise SystemExit(f'Expected one Race joystick; found {len(results)}')
    canonical = json.dumps(results[0], sort_keys=True, separators=(',', ':')).encode()
    print(json.dumps({'report_usage_pages': results[0], 'map_sha256': hashlib.sha256(canonical).hexdigest()}, indent=2))


if __name__ == '__main__':
    main()
