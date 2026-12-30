"""Neutral capture container + strict parser.

Phase 0 has no real captures yet, so this module defines the container the
project will convert USBPcap/JSONL captures into, parses it with strict bounds
checks, and refuses to guess semantics. It never emits packets anywhere: this
is decode/replay-only. Container: JSONL, one frame per line:
    {"dir": "in"|"out"|"feature", "data": "<hex>", "ts": 123.4, "note": "..."}
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field

MAX_FRAME_BYTES = 65536
VALID_DIRECTIONS = {"in", "out", "feature"}


@dataclass
class Frame:
    index: int
    direction: str
    data: bytes
    ts: float | None = None
    note: str = ""
    extra: dict = field(default_factory=dict)

    def report_id_guess(self) -> int | None:
        """First-byte report-ID guess. HID report IDs are a plausible but
        UNVERIFIED interpretation for vendor traffic; standard boot-protocol
        reports have no ID. Never use this to synthesize writes."""
        return self.data[0] if self.data else None


@dataclass
class ParseError:
    line: int
    problem: str


def parse_jsonl(text: str) -> tuple[list[Frame], list[ParseError]]:
    """Parse container text. Content problems become ParseError entries, never
    exceptions, so malformed captures are inspectable."""
    frames: list[Frame] = []
    errors: list[ParseError] = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except (ValueError, RecursionError):
            errors.append(ParseError(lineno, "invalid JSON"))
            continue
        if not isinstance(obj, dict):
            errors.append(ParseError(lineno, "frame is not a json object"))
            continue
        direction = obj.get("dir")
        data_hex = obj.get("data")
        if not isinstance(direction, str) or direction not in VALID_DIRECTIONS:
            errors.append(ParseError(lineno, f"bad dir: {direction!r}"))
            continue
        if not isinstance(data_hex, str):
            errors.append(ParseError(lineno, "missing/invalid data field"))
            continue
        try:
            data = bytes.fromhex(data_hex)
        except ValueError:
            errors.append(ParseError(lineno, "data is not valid hex"))
            continue
        if len(data) > MAX_FRAME_BYTES:
            errors.append(ParseError(lineno, f"frame too large: {len(data)}"))
            continue
        known = {"dir", "data", "ts", "note"}
        extra = {k: v for k, v in obj.items() if k not in known}
        ts = obj.get("ts")
        if ts is not None:
            try:
                if type(ts) not in (int, float) or not math.isfinite(ts):
                    raise ValueError
                ts = float(ts)
            except (OverflowError, ValueError):
                errors.append(ParseError(lineno, "timestamp must be a finite number"))
                continue
        frames.append(
            Frame(
                index=len(frames),
                direction=direction,
                data=data,
                ts=ts,
                note=str(obj.get("note", "")),
                extra=extra,
            )
        )
    return frames, errors


def summarize(frames: list[Frame]) -> dict:
    if not frames:
        return {"frames": 0}
    by_dir: dict[str, int] = {}
    for f in frames:
        by_dir[f.direction] = by_dir.get(f.direction, 0) + 1
    lengths = [len(f.data) for f in frames]
    rid_hist: dict[str, int] = {}
    for f in frames:
        rid = f.report_id_guess()
        key = "none" if rid is None else f"0x{rid:02X}"
        rid_hist[key] = rid_hist.get(key, 0) + 1
    return {
        "frames": len(frames),
        "by_direction": by_dir,
        "length_min": min(lengths),
        "length_max": max(lengths),
        "report_id_histogram_hypothesis": rid_hist,
    }


def _printable_preview(data: bytes, width: int = 32) -> str:
    text = "".join(chr(b) if 0x20 <= b < 0x7F else "." for b in data[:width])
    return text + ("…" if len(data) > width else "")


def decode_lines(frames: list[Frame], limit: int = 200) -> list[str]:
    """Human-readable per-frame decode. Report-ID column is explicitly a guess."""
    out = []
    for f in frames[:limit]:
        rid = f.report_id_guess()
        rid_s = "-" if rid is None else f"0x{rid:02X}?"
        out.append(
            f"#{f.index:>4} {f.direction:<7} len={len(f.data):<5} rid={rid_s} "
            f"{f.data.hex(' ')}  |{_printable_preview(f.data)}"
        )
    if len(frames) > limit:
        out.append(f"… {len(frames) - limit} more frames")
    return out


def to_jsonl(frames: list[Frame]) -> str:
    lines = []
    for f in frames:
        obj: dict = {"dir": f.direction, "data": f.data.hex()}
        if f.ts is not None:
            obj["ts"] = f.ts
        if f.note:
            obj["note"] = f.note
        obj.update(f.extra)
        lines.append(json.dumps(obj))
    return "\n".join(lines) + "\n"
