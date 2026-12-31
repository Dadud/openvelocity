"""USB capture conversion, on synthetic pcap/pcapng files built here (no real captures)."""

import json
import struct

import pytest

from openvelocity import capture, usb_capture as uc

DEVICE_DESCRIPTOR = bytes([0x12, 0x01, 0x00, 0x02, 0, 0, 0, 64]) + struct.pack("<HH", 0x10F5, 0x7077) + bytes(6)
OTHER_DESCRIPTOR = bytes([0x12, 0x01, 0x00, 0x02, 0, 0, 0, 64]) + struct.pack("<HH", 0x046D, 0xC52B) + bytes(6)


# ---- USBPcap (Windows) builders

def usbpcap(irp, dev, ep, xfer, data=b"", completion=False, stage=None, bus=1):
    hlen = 28 if stage is not None else 27
    head = struct.pack("<HQIHBHHBBI", hlen, irp, 0, 0, 1 if completion else 0, bus, dev, ep, xfer, len(data))
    if stage is not None:
        head += bytes([stage])
    return head + data


def pcapng(packets, linktype=uc.LINKTYPE_USBPCAP):
    def block(btype, body):
        body += b"\x00" * (-len(body) % 4)
        n = len(body) + 12
        return struct.pack("<II", btype, n) + body + struct.pack("<I", n)

    out = block(0x0A0D0D0A, struct.pack("<IHHq", 0x1A2B3C4D, 1, 0, -1))
    out += block(1, struct.pack("<HHI", linktype, 0, 65535))  # default 1 us resolution
    for i, pkt in enumerate(packets):
        ts = 1_000_000 + i * 1000
        out += block(6, struct.pack("<IIIII", 0, ts >> 32, ts & 0xFFFFFFFF, len(pkt), len(pkt)) + pkt)
    return out


def setup_packet(bm, req, wvalue, windex=0, wlength=0):
    return struct.pack("<BBHHH", bm, req, wvalue, windex, wlength)


def windows_session():
    get_desc = setup_packet(0x80, 0x06, 0x0100, 0, 18)
    set_feature = setup_packet(0x21, 0x09, 0x0305, 0, 5)
    get_feature = setup_packet(0xA1, 0x01, 0x0306, 0, 5)
    return [
        # descriptors for the wheel (device 3) and a mouse (device 4)
        usbpcap(10, 3, 0x80, 2, get_desc, stage=0),
        usbpcap(10, 3, 0x80, 2, DEVICE_DESCRIPTOR, completion=True, stage=3),
        usbpcap(11, 4, 0x80, 2, get_desc, stage=0),
        usbpcap(11, 4, 0x80, 2, OTHER_DESCRIPTOR, completion=True, stage=3),
        # interrupt IN heartbeat: request goes down empty, data comes back
        usbpcap(20, 3, 0x81, 1, b""),
        usbpcap(20, 3, 0x81, 1, bytes([0x67]) + bytes(55), completion=True),
        # interrupt OUT: data travels down; the completion carries none
        usbpcap(21, 3, 0x02, 1, bytes([0x24, 1, 2])),
        usbpcap(21, 3, 0x02, 1, b"", completion=True),
        # HID SET_REPORT (feature 5): setup, then data stage
        usbpcap(22, 3, 0x00, 2, set_feature, stage=0),
        usbpcap(22, 3, 0x00, 2, bytes([5, 0, 0, 0, 0]), stage=1),
        # HID GET_REPORT (feature 6): setup, data on completion
        usbpcap(23, 3, 0x80, 2, get_feature, stage=0),
        usbpcap(23, 3, 0x80, 2, bytes([6, 9, 9, 9, 9]), completion=True, stage=3),
        # the mouse's input must not leak into the output
        usbpcap(30, 4, 0x81, 1, bytes([1, 2, 3]), completion=True),
    ]


def test_usbpcap_pcapng_converts_wheel_hid_traffic_only():
    events = uc.events_from_file(pcapng(windows_session()))
    frames, summary = uc.convert(events)
    got = [(f.direction, f.transfer, f.endpoint, f.data[:1].hex()) for f in frames]
    assert got == [
        ("in", "interrupt", 0x81, "67"),
        ("out", "interrupt", 0x02, "24"),
        ("feature", "control", 0x00, "05"),
        ("feature", "control", 0x80, "06"),
    ]
    assert summary["device"] == 3
    assert summary["skipped"] == {"standard or vendor control request": 1}
    assert frames[2].setup == setup_packet(0x21, 0x09, 0x0305, 0, 5)
    assert frames[0].ts == 0.005  # seconds after the wheel's first event


def test_converted_jsonl_round_trips_through_the_container():
    frames, _ = uc.convert(uc.events_from_file(pcapng(windows_session())))
    parsed, errors = capture.parse_jsonl(capture.to_jsonl(frames))
    assert errors == []
    assert [(f.direction, f.endpoint, f.transfer, f.setup, f.data) for f in parsed] == [
        (f.direction, f.endpoint, f.transfer, f.setup, f.data) for f in frames
    ]


def test_ambiguous_device_needs_an_explicit_choice():
    packets = [p for p in windows_session() if struct.unpack_from("<H", p, 19)[0] == 3]
    packets = packets[2:]  # drop the wheel's descriptor exchange
    events = uc.events_from_file(pcapng(packets))
    with pytest.raises(uc.CaptureFormatError, match="--device"):
        uc.convert(events)
    frames, _ = uc.convert(events, device=3)
    assert len(frames) == 4


def test_non_usb_capture_is_refused():
    with pytest.raises(uc.CaptureFormatError, match="link type 1"):
        uc.events_from_file(pcapng([b"\x00" * 60], linktype=1))


def test_garbage_is_refused():
    with pytest.raises(uc.CaptureFormatError):
        uc.events_from_file(b"definitely not a capture file at all")


# ---- Linux usbmon builders (classic pcap, link type 189)

def usbmon(urb, ev, xfer, ep, dev, data=b"", setup=None, bus=2):
    head = struct.pack(
        "<QcBBBHcc", urb, ev, xfer, ep, dev, bus, b"\x00" if setup else b"-", b"\x00" if data else b"<"
    )
    head += struct.pack("<qiiII", 100, 5000, 0, len(data), len(data))
    head += setup if setup else bytes(8)
    return head + data


def pcap(packets, linktype=uc.LINKTYPE_USB_LINUX):
    out = struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, linktype)
    for i, pkt in enumerate(packets):
        out += struct.pack("<IIII", 100, i, len(pkt), len(pkt)) + pkt
    return out


def test_usbmon_pcap_converts():
    get_desc = setup_packet(0x80, 0x06, 0x0100, 0, 18)
    set_output = setup_packet(0x21, 0x09, 0x0224, 0, 3)
    packets = [
        usbmon(1, b"S", 2, 0x80, 7, setup=get_desc),
        usbmon(1, b"C", 2, 0x80, 7, DEVICE_DESCRIPTOR),
        usbmon(2, b"S", 2, 0x00, 7, bytes([0x24, 1, 2]), setup=set_output),
        usbmon(3, b"C", 1, 0x81, 7, bytes([0x01]) + bytes(56)),
    ]
    frames, summary = uc.convert(uc.events_from_file(pcap(packets)))
    assert [(f.direction, f.transfer, f.data[0]) for f in frames] == [
        ("out", "control", 0x24), ("in", "interrupt", 0x01)
    ]
    assert summary["device"] == 7


def test_cli_writes_jsonl_and_summary(tmp_path, capsys):
    src = tmp_path / "trace.pcapng"
    src.write_bytes(pcapng(windows_session()))
    out = tmp_path / "trace.jsonl"
    assert uc.main([str(src), str(out)]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["frames_written"] == 4
    assert len(out.read_text().splitlines()) == 4


def test_container_rejects_bad_usb_fields():
    lines = [
        json.dumps({"dir": "in", "data": "00", "ep": 300}),
        json.dumps({"dir": "in", "data": "00", "xfer": "radio"}),
        json.dumps({"dir": "in", "data": "00", "setup": "0102"}),
        json.dumps({"dir": "in", "data": "00", "xfer": "interrupt", "setup": "00" * 8}),
    ]
    frames, errors = capture.parse_jsonl("\n".join(lines))
    assert frames == [] and len(errors) == 4


def test_truncated_files_fail_cleanly():
    blob = pcapng(windows_session())
    whole, _ = uc.convert(uc.events_from_file(blob))
    for cut in range(0, len(blob), 7):
        try:
            frames, _ = uc.convert(uc.events_from_file(blob[:cut]))
        except (uc.CaptureFormatError, struct.error):
            continue
        assert frames == whole[:len(frames)]  # never something the file doesn't say


def test_capture_convert_command(tmp_path, capsys):
    from openvelocity.cli import main

    src, out = tmp_path / "in.pcapng", tmp_path / "out.jsonl"
    src.write_bytes(pcapng(windows_session()))
    assert main(["capture", "convert", str(src), "--out", str(out)]) == 0
    before = out.read_bytes()
    assert before and main(["capture", "convert", str(src), "--out", str(out)]) == 2
    assert out.read_bytes() == before
    assert main(["capture", "convert", str(src)]) == 2
    assert main(["capture", "decode", str(out), "--out", "x"]) == 2
    capsys.readouterr()
