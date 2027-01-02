"""Compare a recording of the stock Tuner's screen update ("Part Two") with what our screen writer would send. Offline; sends nothing.

    python -m openvelocity.screen_recording CAPTURE.pcap FOLDER

CAPTURE is what USBPcap made meanwhile. FOLDER holds the Tuner's screen files, at any depth. The result says whether the Tuner writes
as we think (EV-356) and whether the real screen answers as `screen_update.py` needs (decision 0013). It holds no serial numbers and
nothing of the maker's files, so it may be shared. The recording itself may not.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import struct
import sys

from .capture import Frame
from .screen_update import ASK, BLOCK, BUFFER, LENGTH, REPORT, RESTART, SLOT, done, keep, pieces
from .update_recording import devices
from .usb_capture import RACE_PID, CaptureFormatError, convert, events_from_file

FILES = {14: "14ShowFile.bin", 16: "16_bg.icl", 22: "22_Config.bin", 23: "23_icon.icl"}
WRITES = "the Tuner writes the way our writer does"
ANSWERS = "the screen answers as our writer needs"


def _keeps(message: bytes) -> int | None:
    """The block number, if this is the message that writes a block."""
    if message[:10] != keep(0)[:10] or len(message) < 12:
        return None
    number = int.from_bytes(message[10:12], "big")
    return number if number < 0x200 and message == keep(number).ljust(len(message), b"\0") else None


def _same_file(blocks: dict[int, bytes], slot: int, data: bytes) -> bool:
    first = slot * (SLOT // BLOCK)
    wanted = [data[i:i + BLOCK] for i in range(0, len(data), BLOCK)]
    return bool(wanted) and all(blocks.get(first + i, b"")[:len(b)] == b for i, b in enumerate(wanted))


def compare(frames: list[Frame], files: dict[int, list[bytes]]) -> dict:
    """`frames` are the wheel's, in order. `files` are the Tuner's own, by slot, each in every version found."""
    blocks: dict[int, bytes] = {}
    sent: list[bytes] = []          # the pieces since the last block was written
    asked: float | None = None      # when the last question went out
    wrote: float | None = None      # when the last block was written, until the screen says so
    as_ours, waits, writes = True, [], []
    other: Counter[str] = Counter()
    shapes: Counter[str] = Counter()
    questions = unread = busy = confirmed = restarts = again = 0
    last: int | None = None
    open_block = False
    for f in frames:
        if f.data[:1] != bytes([REPORT]):
            continue
        ts = f.ts or 0.0
        if f.direction == "in":
            shapes[f"{len(f.data)} bytes, starts {f.data[:10].hex()}"] += 1
            said = done(f.data)
            unread += said is None
            busy += said is False
            if said is not None and asked is not None:
                waits.append(1000 * (ts - asked))
                asked = None
            if said and open_block:
                confirmed, open_block = confirmed + 1, False
                if wrote is not None:
                    writes.append(1000 * (ts - wrote))
            continue
        message = f.data
        as_ours &= len(message) == LENGTH
        number = _keeps(message)
        if number is not None and not sent and number == last:   # the Tuner says it again while the screen is busy or silent (EV-396)
            again += 1
        elif number is not None:
            last = number
            body = b"".join(m[8:2 + m[1]] for m in sent)
            # the same pieces, in the same order, for the same addresses
            as_ours &= bool(sent) and len(body) <= BLOCK and not len(body) % 2 and sent == [p.ljust(LENGTH, b"\0") for p in pieces(body)]
            blocks[number], sent, wrote, open_block = body, [], ts, True
        elif message == ASK.ljust(len(message), b"\0"):
            questions, asked = questions + 1, ts
        elif message == RESTART.ljust(len(message), b"\0"):
            restarts += 1
        elif message[2:4] == b"\x5a\xa5" and message[5:6] == b"\x82" and int.from_bytes(message[6:8], "big") >= BUFFER:
            sent.append(message)
        else:
            other[f"starts {message[:8].hex()}"] += 1
    runs: list[list[int]] = []
    for n in sorted(blocks):
        if runs and n == runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    return {
        "blocks written": len(blocks), "where": [f"slot {a * BLOCK // SLOT}: blocks {a:#x} to {b:#x}" for a, b in runs],
        "same as the Tuner's file": {FILES[s]: any(_same_file(blocks, s, d) for d in files.get(s, [])) if files.get(s) else "file not found"
                                     for s in FILES},
        WRITES: as_ours and bool(blocks) and not sent and not other and restarts == 1,
        ANSWERS: bool(blocks) and confirmed >= len(blocks) and not unread,
        "blocks the screen said it wrote": confirmed, "write messages sent again": again, "questions": questions, "answers that mean still busy": busy,
        "answers our writer can't read": unread, "restart messages": restarts, "other messages": dict(other.most_common(8)),
        "answers": dict(shapes.most_common(8)),
        "longest wait for an answer, ms": round(max(waits), 1) if waits else None,
        "longest time to write a block, ms": round(max(writes), 1) if writes else None,
    }


def study(data: bytes, files: dict[int, list[bytes]]) -> dict:
    events = events_from_file(data)
    found = devices(events, RACE_PID)   # a new address after each restart
    if not found:
        raise CaptureFormatError(f"the wheel (10F5:{RACE_PID:04X}) isn't in the recording")
    frames = [f for d in found for f in convert(events, d)[0]]
    return {**compare(frames, files), "times the wheel appeared": len(found)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("capture", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args(argv)
    try:
        files = {slot: [p.read_bytes() for p in sorted(args.folder.rglob(name))] for slot, name in FILES.items()}
        result = study(args.capture.read_bytes(), files)
    except (OSError, CaptureFormatError, struct.error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result[WRITES] and result[ANSWERS] and all(v is True for v in result["same as the Tuner's file"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
