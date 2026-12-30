"""Neutral capture container + strict parser.

Phase 0 has no real captures yet, so this module defines the container the
project will convert USBPcap/JSONL captures into, parses it with strict bounds
checks, and refuses to guess semantics. It never emits packets anywhere: this
is decode/replay-only. Container: JSONL, one frame per line:
    {"dir": "in"|"out"|"feature", "data": "<hex>", "ts": 123.4, "note": "..."}

Optional USB fields (container v2), written by converters from native USB captures
(see usb_capture.py) and validated strictly when present:
    "ep": 0-255        endpoint address, bit 0x80 set for device-to-host
    "xfer": "control" | "interrupt" | "bulk" | "isoch"
    "setup": "<16 hex>" the 8-byte control SETUP packet (control transfers only)
Unknown extra keys are kept as-is in Frame.extra.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field

MAX_FRAME_BYTES = 65536
VALID_DIRECTIONS = {"in", "out", "feature"}
VALID_TRANSFERS = {"control", "interrupt", "bulk", "isoch"}


@dataclass
class Frame:
    index: int
    direction: str
    data: bytes
    ts: float | None = None
    note: str = ""
    extra: dict = field(default_factory=dict)
    endpoint: int | None = None
    transfer: str | None = None
    setup: bytes | None = None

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
        known = {"dir", "data", "ts", "note", "ep", "xfer", "setup"}
        extra = {k: v for k, v in obj.items() if k not in known}
        usb, problem = _parse_usb_fields(obj)
        if problem:
            errors.append(ParseError(lineno, problem))
            continue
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
                **usb,
            )
        )
    return frames, errors


def _parse_usb_fields(obj: dict) -> tuple[dict, str | None]:
    usb: dict = {}
    if "ep" in obj:
        ep = obj["ep"]
        if type(ep) is not int or not 0 <= ep <= 0xFF:
            return {}, "ep must be an integer 0-255"
        usb["endpoint"] = ep
    if "xfer" in obj:
        if obj["xfer"] not in VALID_TRANSFERS:
            return {}, f"bad xfer: {obj['xfer']!r}"
        usb["transfer"] = obj["xfer"]
    if "setup" in obj:
        raw = obj["setup"]
        try:
            setup = bytes.fromhex(raw) if isinstance(raw, str) else None
        except ValueError:
            setup = None
        if setup is None or len(setup) != 8:
            return {}, "setup must be 8 bytes of hex"
        if usb.get("transfer") not in (None, "control"):
            return {}, "setup is only valid on control transfers"
        usb["setup"] = setup
    return usb, None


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
    by_ep: dict[str, int] = {}
    for f in frames:
        if f.endpoint is not None:
            key = f"0x{f.endpoint:02X}/{f.transfer or '?'}"
            by_ep[key] = by_ep.get(key, 0) + 1
    extra = {"by_endpoint": by_ep} if by_ep else {}
    return {
        "frames": len(frames),
        **extra,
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
        ep_s = "" if f.endpoint is None else f"ep=0x{f.endpoint:02X} "
        out.append(
            f"#{f.index:>4} {f.direction:<7} {ep_s}len={len(f.data):<5} rid={rid_s} "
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
        if f.endpoint is not None:
            obj["ep"] = f.endpoint
        if f.transfer is not None:
            obj["xfer"] = f.transfer
        if f.setup is not None:
            obj["setup"] = f.setup.hex()
        obj.update(f.extra)
        lines.append(json.dumps(obj))
    return "\n".join(lines) + "\n"
