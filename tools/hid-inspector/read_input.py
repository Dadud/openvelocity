#!/usr/bin/env python3
"""Collect unsolicited wheel input with GENERIC_READ only; never send reports."""
import argparse
import ctypes as c
from ctypes import wintypes as w
import json
from collections import Counter
from pathlib import Path
import time

from read_caps import hid_device_paths, query_caps


class Overlapped(c.Structure):
    _fields_ = [('internal', c.c_size_t), ('internal_high', c.c_size_t),
                ('offset', w.DWORD), ('offset_high', w.DWORD), ('event', w.HANDLE)]


def collect(path, size, limit, timeout_ms=1000):
    kernel = c.WinDLL('kernel32', use_last_error=True)
    h, d, p = w.HANDLE, w.DWORD, c.c_void_p
    ovp, dp = c.POINTER(Overlapped), c.POINTER(d)
    for name, result, args in (
        ('CreateFileW', h, [w.LPCWSTR, d, d, p, d, d, h]),
        ('CreateEventW', h, [p, w.BOOL, w.BOOL, w.LPCWSTR]),
        ('CloseHandle', w.BOOL, [h]), ('ResetEvent', w.BOOL, [h]),
        ('ReadFile', w.BOOL, [h, p, d, dp, ovp]),
        ('GetOverlappedResultEx', w.BOOL, [h, ovp, dp, d, w.BOOL]),
        ('GetOverlappedResult', w.BOOL, [h, ovp, dp, w.BOOL]),
        ('CancelIoEx', w.BOOL, [h, ovp]),
    ):
        fn = getattr(kernel, name)
        fn.restype, fn.argtypes = result, args
    handle = kernel.CreateFileW(path, 0x80000000, 3, None, 3, 0x40000000, None)
    if handle == p(-1).value:
        raise c.WinError(c.get_last_error())
    try:
        event = kernel.CreateEventW(None, True, False, None)
        if not event:
            raise c.WinError(c.get_last_error())
        try:
            frames = []
            start = time.monotonic()
            for _ in range(limit):
                kernel.ResetEvent(event)
                op = Overlapped(event=event)
                buf, done = c.create_string_buffer(size), d()
                if not kernel.ReadFile(handle, buf, size, c.byref(done), c.byref(op)):
                    error = c.get_last_error()
                    if error != 997:  # ERROR_IO_PENDING
                        raise c.WinError(error)
                    try:
                        ok = kernel.GetOverlappedResultEx(handle, c.byref(op), c.byref(done), timeout_ms, False)
                        error = c.get_last_error() if not ok else 0
                    finally:
                        # Drain the asynchronous operation before releasing its buffers.
                        kernel.CancelIoEx(handle, c.byref(op))
                        kernel.GetOverlappedResult(handle, c.byref(op), c.byref(done), True)
                    if error == 258:  # WAIT_TIMEOUT
                        break
                    if error:
                        raise c.WinError(error)
                if not done.value:
                    break
                frames.append({'dir': 'in', 'data': buf.raw[:done.value].hex(),
                               'ts': round(time.monotonic() - start, 6)})
            return frames
        finally:
            kernel.CloseHandle(event)
    finally:
        kernel.CloseHandle(handle)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--count', type=int, choices=range(1, 101), default=24, metavar='1..100')
    parser.add_argument('--timeout-ms', type=int, default=1000, help='per-read wait, 100..30000 ms')
    parser.add_argument('--out', type=Path, help='new local JSONL file; use an ignored captures/ path')
    args = parser.parse_args()
    if not 100 <= args.timeout_ms <= 30000:
        parser.exit(1, 'Invalid per-read timeout\n')
    paths = hid_device_paths(0x10F5, 0x7077)
    matches = []
    for path in paths:
        caps = query_caps(path).get('caps', {})
        if caps.get('usage_page', '').startswith('0x0001 ') and caps.get('usage') == '0x0004':
            matches.append((path, caps['input_report_byte_length']))
    if len(matches) != 1:
        parser.exit(1, f'Expected exactly one VelocityOne Race joystick collection; found {len(matches)}\n')
    path, size = matches[0]
    if not 1 <= size <= 4096:
        parser.exit(1, 'Invalid Windows input report length\n')
    try:
        frames = collect(path, size, args.count, args.timeout_ms)
    except OSError as exc:
        parser.exit(1, f'Input read failed: {exc}\n')
    if not frames:
        parser.exit(1, 'No input reports arrived within the read timeout\n')
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open('x', encoding='utf-8') as f:
            for frame in frames:
                f.write(json.dumps(frame) + '\n')
    print(json.dumps({'frames': len(frames), 'windows_report_lengths': dict(Counter(len(r['data']) // 2 for r in frames)),
                      'first_byte_counts': dict(Counter(r['data'][:2] for r in frames))}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
