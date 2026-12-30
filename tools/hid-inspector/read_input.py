#!/usr/bin/env python3
"""Collect unsolicited wheel input with GENERIC_READ only; never send reports."""
import argparse
import json
from collections import Counter
from pathlib import Path

from read_caps import hid_device_paths, query_caps  # also puts src/ on sys.path
from openvelocity.hid_windows import read_reports


def collect(path, size, limit, timeout_ms=1000):
    frames = []
    for ts, report in read_reports(path, size, timeout_ms):
        if report is None:
            break
        frames.append({'dir': 'in', 'data': report.hex(), 'ts': ts})
        if len(frames) >= limit:
            break
    return frames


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
