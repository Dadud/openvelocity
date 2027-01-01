"""Hearing the wheel through the recorder, with made-up recordings and a stand-in for USBPcap."""
import struct
import sys
import time

import pytest
from test_usb_capture import usbpcap

from openvelocity import cable

HEAD = struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 249)
WHEEL, LOADER = (0x10F5, 0x7077), (0x10F5, 0x7078)
REPLY = bytes.fromhex("0199009999999999")


def record(packet, when=0):
    return struct.pack("<IIII", when, 0, len(packet), len(packet)) + packet


def says(device, vendor, product):
    return record(usbpcap(1, device, 0x80, 2, bytes((0x12, 1)) + bytes(6) + struct.pack("<HH", vendor, product) + bytes(6),
                          completion=True, stage=3))


def message(device, data, **how):
    return record(usbpcap(2, device, 0x81, 1, data, **{"completion": True, **how}))


def test_it_keeps_the_wheel_and_drops_the_keyboard():
    ear = cable.Ear()
    ear.feed(HEAD + says(3, 0x046D, 1) + says(5, *WHEEL) + message(3, b"typing") + message(5, b"\x67\x81\x01") + message(9, b"x")
             + message(5, b"", completion=False))
    assert ear.read(WHEEL, 0) == b"\x67\x81\x01" and ear.read(WHEEL, 0) is None
    assert b"typing" not in repr(vars(ear)).encode() and ear.rest == b""


def test_a_recording_in_any_pieces_gives_the_same():
    whole = HEAD + says(5, *WHEEL) + b"".join(message(5, bytes([1, n])) for n in range(20))
    for step in (1, 7, 16, 100):
        ear = cable.Ear()
        for at in range(0, len(whole), step):
            ear.feed(whole[at:at + step])
        assert [ear.read(WHEEL, 0)[1] for _ in range(20)] == list(range(20)) and ear.count[WHEEL] == 20


def test_it_knows_how_late_it_hears():
    ear = cable.Ear()
    packet = usbpcap(2, 5, 0x81, 1, b"x", completion=True)
    ear.feed(HEAD + says(5, *WHEEL) + record(packet, int(time.time()) - 50))
    assert 49 < ear.delay < 53


def test_update_mode_is_known_from_its_arrival_also_at_an_address_used_before():
    ear = cable.Ear()
    ear.feed(HEAD + says(5, *WHEEL) + message(5, b"old"))
    assert ear.knows(WHEEL) and not ear.knows(LOADER)
    ear.feed(says(5, *LOADER) + message(5, REPLY))
    assert ear.knows(LOADER) and not ear.knows(WHEEL) and ear.read(LOADER, 0) == REPLY
    ear.feed(says(5, 0x046D, 1) + message(5, b"typing"))
    assert not ear.knows(LOADER) and ear.read(LOADER, 0) is None


@pytest.mark.parametrize("bad", [b"not a recording" * 3, HEAD[:20] + struct.pack("<I", 1), HEAD + struct.pack("<IIII", 0, 0, 1 << 30, 0)])
def test_nonsense_is_an_error_and_not_silence(bad):
    ear = cable.Ear()
    ear.feed(bad)
    assert not ear.knows(WHEEL)
    with pytest.raises(OSError):
        ear.read(WHEEL, 0)


def test_a_recorder_program_is_read_live_and_its_end_is_noticed(monkeypatch, tmp_path):
    """A small program in USBPcap's place: it writes a little, waits, writes more and stops."""
    data = tmp_path / "data"
    data.write_bytes(HEAD + says(5, *LOADER))
    (tmp_path / "late").write_bytes(message(5, REPLY))
    script = tmp_path / "recorder.py"
    script.write_text("import sys, time\nfrom pathlib import Path\nhere = Path(__file__).parent\nout = sys.stdout.buffer\n"
                      "out.write((here / 'data').read_bytes()); out.flush(); time.sleep(0.5)\n"
                      "out.write((here / 'late').read_bytes()); out.flush(); time.sleep(0.5)\n")
    real = cable.subprocess.Popen
    monkeypatch.setattr(cable.subprocess, "Popen", lambda args, **how: real([sys.executable, str(script)], **how))
    monkeypatch.setattr(cable, "hubs", lambda program: [r"\\.\USBPcap1"])
    recorder, name = cable.find([WHEEL, LOADER], 20, program=script)
    start = time.monotonic()
    assert name == LOADER and recorder.ear.read(LOADER, 20) == REPLY and time.monotonic() - start < 10
    with pytest.raises(OSError, match="stopped"):
        recorder.ear.read(LOADER, 20)
    recorder.stop()
    with pytest.raises(OSError, match="doesn't see"):
        cable.find([WHEEL], 1, program=script)
    with pytest.raises(OSError, match="isn't installed"):
        cable.find([WHEEL], 1, program=tmp_path / "nothing")
