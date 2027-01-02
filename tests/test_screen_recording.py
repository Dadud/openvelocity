"""Recordings of the Tuner's screen update, made up. Every byte is spelled out here instead of taken from our writer."""
import struct

import pytest
from test_usb_capture import pcapng, setup_packet, usbpcap

from openvelocity import screen_recording as sr
from openvelocity.usb_capture import CaptureFormatError

FILES = {14: bytes(i * 7 & 255 for i in range(56416)), 16: bytes(i * 5 & 255 for i in range(70000)),
         22: bytes(i * 3 & 255 for i in range(131076)), 23: bytes(i * 11 & 255 for i in range(33000))}
FIRST = {14: 0x70, 16: 0x80, 22: 0xB0, 23: 0xB8}
YES, BUSY = bytes.fromhex("2409 5aa5068300aa010000".replace(" ", "")), bytes.fromhex("24095aa5068300aa015a02")


def update(files=FILES):
    """What goes each way, as (out?, data)."""
    told = []
    for slot, data in files.items():
        for n in range(0, len(data), 32768):
            block = data[n:n + 32768]
            for at in range(0, len(block), 56):
                part = block[at:at + 56]
                told.append((True, bytes([0x24, len(part) + 6, 0x5A, 0xA5, len(part) + 3, 0x82]) + struct.pack(">H", 0x8000 + at // 2) + part))
            told.append((True, bytes.fromhex("24125aa50f8200aa5a02") + b"\0" + bytes([FIRST[slot] + n // 32768]) + bytes.fromhex("8000002200000000")))
            told += [(True, bytes.fromhex("24075aa5048300aa01")), (False, BUSY), (True, bytes.fromhex("24075aa5048300aa01")), (False, YES)]
    return [*told, (True, bytes.fromhex("240a5aa5078200 0455aa5aa5".replace(" ", "")))]


def recording(told, pid=0x7077):
    descriptor = bytes((0x12, 1)) + bytes(6) + struct.pack("<HH", 0x10F5, pid) + bytes(6)
    packets = [usbpcap(1, 5, 0, 2, setup_packet(0x80, 6, 0x0100), stage=0), usbpcap(1, 5, 0x80, 2, descriptor, completion=True, stage=3)]
    for n, (out, data) in enumerate(told):
        packets.append(usbpcap(10 + n, 5, 0x01 if out else 0x81, 1, data.ljust(64, b"\0"), completion=not out))
    return pcapng(packets)


def study(told, files=FILES):
    return sr.study(recording(told), {slot: [b"another version", data] for slot, data in files.items()})


def test_the_expected_update_is_recognised():
    got = study(update())
    assert got[sr.WRITES] and got[sr.ANSWERS] and all(v is True for v in got["same as the Tuner's file"].values())
    assert got["blocks written"] == 2 + 3 + 5 + 2 and got["answers that mean still busy"] == 12
    assert got["where"][0] == "slot 14: blocks 0x70 to 0x71"


def test_a_write_message_sent_again_changes_nothing():
    """What the real Tuner does when the screen is busy (EV-396)."""
    told, more = update(), []
    for x in told:
        if x == (True, bytes.fromhex("24075aa5048300aa01")) and more[-1] == (False, BUSY):
            more.append(next(y for y in reversed(more) if y[1][:6] == bytes.fromhex("24125aa50f82")))
        more.append(x)
    got = study(more)
    assert got[sr.WRITES] and got[sr.ANSWERS] and got["write messages sent again"] == 12 == got["blocks the screen said it wrote"]
    assert all(v is True for v in got["same as the Tuner's file"].values())
    # but not for a block whose pieces never came
    first = more.index(next(y for y in more if y[1][:6] == bytes.fromhex("24125aa50f82")))
    other = bytearray(more[first][1])
    other[11] += 9
    assert not study(more[:first + 1] + [(True, bytes(other))] + more[first + 1:])[sr.WRITES]


def changed(told, n, data):
    return [*told[:n], (told[n][0], data), *told[n + 1:]]


def test_a_changed_byte_is_found_in_its_file():
    told = update()
    got = study(changed(told, 700, told[700][1][:30] + bytes([told[700][1][30] ^ 1]) + told[700][1][31:]))
    assert list(got["same as the Tuner's file"].values()).count(False) == 1


@pytest.mark.parametrize("change", [
    lambda t: t[:20] + t[21:],                                   # a piece missing
    lambda t: t[:20] + [t[21], t[20]] + t[22:],                  # two swapped
    lambda t: t[:-1],                                            # no restart
    lambda t: t[:20] + [(True, bytes.fromhex("24075aa5048300ab01"))] + t[20:],   # something we don't know
])
def test_another_way_of_writing_is_found(change):
    assert not study(change(update()))[sr.WRITES]


def test_answers_our_writer_could_not_use_are_found():
    told = update()
    silent = [x for x in told if x[0]]
    assert study(silent)[sr.WRITES] and not study(silent)[sr.ANSWERS]
    assert not study([x for x in told if x[1] != YES])[sr.ANSWERS]
    strange = study([(out, b"\x24\x06\x5a\xa5\x03\x82OK" if data == YES else data) for out, data in told])
    assert not strange[sr.ANSWERS] and strange["answers our writer can't read"] == 12
    first = next(n for n, x in enumerate(told) if x[1] == YES)
    assert not study(told[:first] + told[first + 1:])[sr.ANSWERS]


def test_missing_files_and_another_device_are_said():
    assert study(update(), {14: FILES[14]})["same as the Tuner's file"]["16_bg.icl"] == "file not found"
    with pytest.raises(CaptureFormatError):
        sr.study(recording(update(), pid=0x7080), {})
