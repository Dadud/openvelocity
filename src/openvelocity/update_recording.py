"""Compare a recording of the stock Tuner's update with what we believe it sends. Offline; sends nothing.

    python -m openvelocity.update_recording CAPTURE.pcap STOCK_BASE_FILE

CAPTURE is what USBPcap made while the vendor's own Tuner put stock back (docs/install-guide.md). The result says whether the
messages match our plan byte for byte, whether the wheel answers each one, and how long everything takes. It holds no
serial numbers and no firmware, so it may be shared. The recording itself may not.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import sys

from .capture import Frame
from .updater_sim import ENTER_BOOT_PACKET, FINISH_PACKET, TAGS, StockPackage, PackageError, boot_packet_erase, stock_plan
from .usb_capture import RACE_VID, CaptureFormatError, UsbEvent, convert, events_from_file

UPDATE_PID = 0x7078
NAMES = {0xC0: "radio", 0xA0: "motor", 0xB0: "panel", 0x80: "main"}


def devices(events: list[UsbEvent], pid: int) -> list[int]:
    """USB addresses whose descriptor names the wheel with this product number, in the order they appear."""
    found = []
    for ev in events:
        d = ev.data
        if (ev.transfer == "control" and len(d) >= 12 and d[:2] == b"\x12\x01"
                and struct.unpack_from("<HH", d, 8) == (RACE_VID, pid) and ev.device not in found):
            found.append(ev.device)
    return found


def _message(frame: Frame) -> bytes:
    """Windows may fill a short message up to the report's length. The filling is reported apart."""
    for short in (FINISH_PACKET, *(boot_packet_erase(tag) for tag in TAGS)):
        if frame.data.startswith(short) and len(set(frame.data[len(short):])) <= 1:
            return short
    return frame.data


def compare(frames: list[Frame], plan: list[bytes]) -> dict:
    """`frames` are those of the wheel in update mode, in order."""
    out = [i for i, f in enumerate(frames) if f.direction == "out"]
    sent = [_message(frames[i]) for i in out]
    fills = sorted({f"{len(frames[i].data)} bytes, filled with {frames[i].data[-1]:02x}"
                    for i, m in zip(out, sent) if len(m) < len(frames[i].data)})
    wrong = next((n for n, (a, b) in enumerate(zip(sent, plan)) if a != b), None)
    if wrong is None and len(sent) != len(plan):
        wrong = min(len(sent), len(plan))
    answers, waits, answered, silent = {}, [], 0, []
    for n, i in enumerate(out):
        until = out[n + 1] if n + 1 < len(out) else len(frames)
        replies = [f for f in frames[i + 1:until] if f.direction == "in"]
        answered += bool(replies)
        if not replies and n < len(out) - 1:
            silent.append(n)
        for f in replies:
            shape = f"{len(f.data)} bytes, starts {f.data[:4].hex()}"
            answers[shape] = answers.get(shape, 0) + 1
        if replies and replies[0].ts is not None and frames[i].ts is not None:
            waits.append(1000 * (replies[0].ts - frames[i].ts))
    parts = {}
    for tag, name in NAMES.items():
        at = [frames[i].ts for i, m in zip(out, sent) if len(m) > 1 and m[1] in (tag, tag + 1) and frames[i].ts is not None]
        if at:
            parts[name] = {"messages": len(at), "seconds": round(at[-1] - at[0], 1),
                           "pause after erase, s": round(at[1] - at[0], 2) if len(at) > 1 else None}
    return {"messages sent": len(sent), "messages in our plan": len(plan), "same as our plan": wrong is None,
            "first difference at message": wrong, "short messages on the wire": fills,
            "messages answered": answered, "every message but the last answered": not silent and len(sent) > 1,
            "answers": dict(sorted(answers.items(), key=lambda kv: -kv[1])[:8]),
            "longest wait for an answer, ms": round(max(waits), 1) if waits else None, "parts": parts}


def study(data: bytes, stock: StockPackage) -> dict:
    events = events_from_file(data)
    updating = devices(events, UPDATE_PID)
    if len(updating) != 1:
        raise CaptureFormatError(f"expected the wheel in update mode (10F5:{UPDATE_PID:04X}) once in the recording, found it "
                                 f"{len(updating)} times")
    result = compare(convert(events, updating[0])[0], stock_plan(stock))
    before = [d for d in devices(events, 0x7077) if d != updating[0]]
    asked = [f.data for d in before for f in convert(events, d)[0] if f.direction == "out" and f.data.startswith(ENTER_BOOT_PACKET)]
    result["asked for update mode"] = sorted({f"{len(a)} bytes, starts {a[:4].hex()}" for a in asked})
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("capture", type=Path)
    parser.add_argument("stock", type=Path)
    args = parser.parse_args(argv)
    try:
        result = study(args.capture.read_bytes(), StockPackage(args.stock.read_bytes()))
    except (OSError, CaptureFormatError, PackageError, struct.error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result["same as our plan"] and result["every message but the last answered"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
