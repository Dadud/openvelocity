"""Convert a native USB capture into the project JSONL container (read-only, offline).

Reads pcap or pcapng files written by USBPcap on Windows (link type 249) or by
Linux usbmon (link types 189 and 220), keeps the HID traffic of one device, and
writes one JSONL frame per transfer with its endpoint and, for control transfers,
its SETUP packet. It never opens a device and never sends anything.

What is kept:
    interrupt IN data     -> dir "in"
    interrupt OUT data    -> dir "out"
    HID class SET_REPORT  -> dir "out" (output report) or "feature" (feature report)
    HID class GET_REPORT  -> dir "in" (input report) or "feature" (feature report)
Standard and vendor control requests (descriptors, configuration) are counted in
the summary and left out, so they can't be mistaken for HID reports.

Usage:
    python -m openvelocity.usb_capture CAPTURE.pcapng OUT.jsonl [--device N]

Raw captures can contain other devices on the same controller. Keep them in the
ignored captures/ folder; share only the converted, single-device JSONL or its
summary, and only after reading it.
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

from . import capture

LINKTYPE_USB_LINUX = 189
LINKTYPE_USBPCAP = 249
LINKTYPE_USB_LINUX_MMAPPED = 220
SUPPORTED_LINKTYPES = {LINKTYPE_USB_LINUX, LINKTYPE_USBPCAP, LINKTYPE_USB_LINUX_MMAPPED}

TRANSFER_NAMES = {0: "isoch", 1: "interrupt", 2: "control", 3: "bulk"}
RACE_VID, RACE_PID = 0x10F5, 0x7077
MAX_PACKET = 1 << 20

HID_GET_REPORT, HID_SET_REPORT = 0x01, 0x09
REPORT_TYPES = {1: "input", 2: "output", 3: "feature"}


class CaptureFormatError(ValueError):
    """The file is not a capture this module can read."""


@dataclass
class UsbEvent:
    """One captured URB event, normalized across USBPcap and usbmon."""

    ts: float
    urb_id: int
    bus: int
    device: int
    endpoint: int           # address, bit 0x80 = IN
    transfer: str
    is_completion: bool     # True when the event travels back from the device side
    setup: bytes | None     # 8-byte SETUP packet, when this event carries it
    data: bytes


# ---------------------------------------------------------------- file readers

def read_packets(blob: bytes) -> tuple[int, list[tuple[float, bytes]]]:
    """Return (link type, [(timestamp seconds, packet bytes)]) from pcap or pcapng."""
    if len(blob) < 24:
        raise CaptureFormatError("file too short for pcap or pcapng")
    magic = blob[:4]
    if magic == b"\x0a\x0d\x0d\x0a":
        return _read_pcapng(blob)
    for endian, nano in (("<", False), (">", False), ("<", True), (">", True)):
        want = 0xA1B23C4D if nano else 0xA1B2C3D4
        if struct.unpack(endian + "I", magic)[0] == want:
            return _read_pcap(blob, endian, nano)
    raise CaptureFormatError("not a pcap or pcapng file")


def _read_pcap(blob: bytes, e: str, nano: bool):
    linktype = struct.unpack_from(e + "I", blob, 20)[0] & 0x0FFFFFFF
    out, off, div = [], 24, 1e9 if nano else 1e6
    while off + 16 <= len(blob):
        sec, frac, incl, _orig = struct.unpack_from(e + "IIII", blob, off)
        off += 16
        if incl > MAX_PACKET or off + incl > len(blob):
            raise CaptureFormatError("truncated pcap record")
        out.append((sec + frac / div, blob[off:off + incl]))
        off += incl
    return linktype, out


def _read_pcapng(blob: bytes):
    e, off, out = "<", 0, []
    interfaces: list[tuple[int, float]] = []   # (link type, seconds per tick)
    while off + 12 <= len(blob):
        btype_raw = blob[off:off + 4]
        if btype_raw == b"\x0a\x0d\x0d\x0a":
            bom = blob[off + 8:off + 12]
            e = "<" if bom == b"\x4d\x3c\x2b\x1a" else ">" if bom == b"\x1a\x2b\x3c\x4d" else None
            if e is None:
                raise CaptureFormatError("bad pcapng byte-order mark")
            interfaces = []
        btype, blen = struct.unpack_from(e + "II", blob, off)
        if blen < 12 or blen % 4 or off + blen > len(blob):
            raise CaptureFormatError("truncated pcapng block")
        body = blob[off + 8:off + blen - 4]
        if btype == 1:  # interface description
            linktype = struct.unpack_from(e + "H", body, 0)[0]
            interfaces.append((linktype, _tsresol(body[8:], e)))
        elif btype in (6, 2):  # enhanced packet, obsolete packet
            if btype == 6:
                iface, hi, lo, cap, _orig = struct.unpack_from(e + "IIIII", body, 0)
                pkt = body[20:20 + cap]
            else:
                iface, _drops, hi, lo, cap, _orig = struct.unpack_from(e + "HHIIII", body, 0)
                pkt = body[20:20 + cap]
            if iface >= len(interfaces):
                raise CaptureFormatError("packet references an unknown interface")
            linktype, tick = interfaces[iface]
            out.append((linktype, ((hi << 32) | lo) * tick, pkt))
        off += blen
    linktypes = {lt for lt, _, _ in out}
    if len(linktypes) > 1:
        raise CaptureFormatError(f"capture mixes link types {sorted(linktypes)}")
    linktype = linktypes.pop() if linktypes else (interfaces[0][0] if interfaces else 0)
    return linktype, [(ts, pkt) for _, ts, pkt in out]


def _tsresol(options: bytes, e: str) -> float:
    off = 0
    while off + 4 <= len(options):
        code, length = struct.unpack_from(e + "HH", options, off)
        if code == 0:
            break
        value = options[off + 4:off + 4 + length]
        if code == 9 and length >= 1:
            r = value[0]
            return 2.0 ** -(r & 0x7F) if r & 0x80 else 10.0 ** -r
        off += 4 + ((length + 3) & ~3)
    return 1e-6


# -------------------------------------------------------------- packet parsers

def parse_usbpcap(ts: float, pkt: bytes) -> UsbEvent | None:
    """USBPcap pseudo-header: 27 bytes, plus a stage byte for control transfers."""
    if len(pkt) < 27:
        return None
    hlen, irp, _status, _function, info, bus, dev, ep, xfer, dlen = struct.unpack_from(
        "<HQIHBHHBBI", pkt, 0
    )
    if hlen < 27 or hlen > len(pkt):
        return None
    name = TRANSFER_NAMES.get(xfer)
    if name is None:
        return None
    data = pkt[hlen:hlen + dlen]
    setup = None
    if name == "control" and hlen >= 28 and pkt[27] == 0 and len(data) >= 8:  # SETUP stage
        setup, data = data[:8], data[8:]
    return UsbEvent(ts, irp, bus, dev, ep, name, bool(info & 1), setup, data)


def parse_usbmon(ts: float, pkt: bytes, header_len: int) -> UsbEvent | None:
    """Linux usbmon binary header (48 bytes, or 64 for the mmapped variant)."""
    if len(pkt) < header_len:
        return None
    urb_id, ev_type, xfer, epnum, devnum, busnum, flag_setup = struct.unpack_from(
        "<QcBBBHc", pkt, 0
    )
    name = TRANSFER_NAMES.get(xfer)
    if name is None or ev_type not in (b"S", b"C"):
        return None
    sec, usec = struct.unpack_from("<qi", pkt, 16)
    setup = pkt[40:48] if flag_setup == b"\x00" and ev_type == b"S" else None
    return UsbEvent(sec + usec / 1e6, urb_id, busnum, devnum, epnum, name,
                    ev_type == b"C", setup, pkt[header_len:])


def events_from_file(blob: bytes) -> list[UsbEvent]:
    linktype, packets = read_packets(blob)
    if linktype not in SUPPORTED_LINKTYPES:
        raise CaptureFormatError(
            f"link type {linktype} is not a USB capture (expected USBPcap 249 or usbmon 189/220)"
        )
    events = []
    for ts, pkt in packets:
        if linktype == LINKTYPE_USBPCAP:
            ev = parse_usbpcap(ts, pkt)
        else:
            ev = parse_usbmon(ts, pkt, 64 if linktype == LINKTYPE_USB_LINUX_MMAPPED else 48)
        if ev is not None:
            events.append(ev)
    return events


# ------------------------------------------------------------- device selection

def find_race_devices(events: list[UsbEvent]) -> set[tuple[int, int]]:
    """(bus, device) pairs whose captured device descriptor says 10F5:7077."""
    found = set()
    for ev in events:
        d = ev.data
        if ev.transfer == "control" and len(d) >= 12 and d[0] == 0x12 and d[1] == 0x01:
            vid, pid = struct.unpack_from("<HH", d, 8)
            if (vid, pid) == (RACE_VID, RACE_PID):
                found.add((ev.bus, ev.device))
    return found


def device_counts(events: list[UsbEvent]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for ev in events:
        key = f"bus {ev.bus} device {ev.device}"
        counts[key] = counts.get(key, 0) + 1
    return counts


# ------------------------------------------------------------------ conversion

def convert(events: list[UsbEvent], device: int | None = None) -> tuple[list[capture.Frame], dict]:
    """Keep one device's HID traffic. Returns (frames, summary)."""
    if device is None:
        race = find_race_devices(events)
        if len(race) != 1:
            raise CaptureFormatError(
                "can't tell which device is the wheel"
                + (" (no 10F5:7077 device descriptor in the capture)" if not race else
                   f" (several match: {sorted(race)})")
                + "; pass --device N. Devices seen: " + json.dumps(device_counts(events))
            )
        (bus, device), = race
        selected = [ev for ev in events if (ev.bus, ev.device) == (bus, device)]
    else:
        selected = [ev for ev in events if ev.device == device]
        buses = {ev.bus for ev in selected}
        if len(buses) > 1:
            raise CaptureFormatError(f"device {device} appears on several buses {sorted(buses)}")

    frames: list[capture.Frame] = []
    skipped: dict[str, int] = {}
    pending_setup: dict[int, bytes] = {}
    t0 = selected[0].ts if selected else 0.0

    def skip(reason: str) -> None:
        skipped[reason] = skipped.get(reason, 0) + 1

    def add(ev: UsbEvent, direction: str, data: bytes, setup: bytes | None = None) -> None:
        frames.append(capture.Frame(
            index=len(frames), direction=direction, data=data, ts=round(ev.ts - t0, 6),
            endpoint=ev.endpoint, transfer=ev.transfer, setup=setup,
        ))

    for ev in selected:
        if ev.transfer == "interrupt":
            is_in = bool(ev.endpoint & 0x80)
            # IN data arrives on completion; OUT data travels on submission.
            if ev.data and ev.is_completion == is_in:
                add(ev, "in" if is_in else "out", ev.data)
            continue
        if ev.transfer != "control":
            skip(f"{ev.transfer} transfer")
            continue
        if ev.setup is not None:
            pending_setup[ev.urb_id] = ev.setup
            if not (ev.setup[0] & 0x80) and ev.data:   # host-to-device data in the same event
                _control(ev, ev.setup, ev.data, add, skip)
                pending_setup.pop(ev.urb_id)
            continue
        setup = pending_setup.get(ev.urb_id)
        if setup is None or not ev.data:
            continue
        device_to_host = bool(setup[0] & 0x80)
        if device_to_host != ev.is_completion:
            continue
        _control(ev, setup, ev.data, add, skip)
        pending_setup.pop(ev.urb_id, None)

    summary = {
        "device": device,
        "events_for_device": len(selected),
        "frames_written": len(frames),
        "skipped": skipped,
        **capture.summarize(frames),
    }
    return frames, summary


def _control(ev, setup: bytes, data: bytes, add, skip) -> None:
    bm, req, wvalue = setup[0], setup[1], struct.unpack_from("<H", setup, 2)[0]
    is_hid_class = (bm & 0x60) == 0x20 and (bm & 0x1F) == 0x01   # class, interface
    kind = REPORT_TYPES.get(wvalue >> 8)
    if not is_hid_class or kind is None or req not in (HID_GET_REPORT, HID_SET_REPORT):
        skip("standard or vendor control request" if not is_hid_class else "other HID class request")
        return
    if kind == "feature":
        direction = "feature"
    elif req == HID_SET_REPORT:
        direction = "out"
    else:
        direction = "in"
    add(ev, direction, data, setup)


# ------------------------------------------------------------------------ CLI

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m openvelocity.usb_capture",
        description="Convert a USBPcap or usbmon capture to the OpenVelocity JSONL container.",
    )
    ap.add_argument("capture", help="pcap or pcapng file (keep it under captures/)")
    ap.add_argument("out", help="JSONL file to write (keep it under captures/)")
    ap.add_argument("--device", type=int, default=None,
                    help="USB device address to keep; default: the one whose descriptor is 10F5:7077")
    args = ap.parse_args(argv)
    try:
        events = events_from_file(Path(args.capture).read_bytes())
        frames, summary = convert(events, args.device)
    except (OSError, CaptureFormatError, struct.error) as exc:
        print(f"usb_capture: {exc}", file=sys.stderr)
        return 2
    Path(args.out).write_text(capture.to_jsonl(frames) if frames else "", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
