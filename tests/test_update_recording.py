"""Recordings of an update, made up. The plan they are compared with is the update model's."""
import struct

from openvelocity import update_recording as ur
from openvelocity import usb_capture as uc
from openvelocity.updater_sim import MIN_PACKAGE_LEN, StockPackage, stock_plan

import pytest
from test_usb_capture import pcapng, usbpcap, setup_packet

STOCK = StockPackage(bytes(i * 7 & 255 for i in range(MIN_PACKAGE_LEN + 99)))
PLAN = stock_plan(STOCK)


def recording(sent, answer=lambda n: True, pid=0x7078, pad=0):
    descriptor = bytes((0x12, 1)) + bytes(6) + struct.pack("<HH", 0x10F5, pid) + bytes(6)
    packets = [usbpcap(1, 5, 0, 2, setup_packet(0x80, 6, 0x0100), stage=0), usbpcap(1, 5, 0x80, 2, descriptor, completion=True, stage=3)]
    for n, message in enumerate(sent):
        packets.append(usbpcap(10 + n, 5, 0x01, 1, message.ljust(pad, b"\0")))
        if answer(n):
            packets.append(usbpcap(10 + n, 5, 0x81, 1, b"\x02\x01", completion=True))
    return pcapng(packets)


def test_the_expected_update_matches():
    got = ur.study(recording(PLAN), STOCK)
    assert got["same as our plan"] and got["every message but the last answered"]
    assert got["messages sent"] == len(PLAN) and sum(p["messages"] for p in got["parts"].values()) >= len(PLAN) - 1


def test_filled_up_messages_still_match_and_are_named():
    got = ur.study(recording(PLAN, pad=64), STOCK)
    assert got["same as our plan"] and got["short messages on the wire"] == ["64 bytes, filled with 00"]


@pytest.mark.parametrize("change,at", [
    (lambda p: p[:9] + [p[9][:20] + bytes([p[9][20] ^ 1]) + p[9][21:]] + p[10:], 9), (lambda p: p[:30] + p[31:], 30), (lambda p: p[:-1], len(PLAN) - 1)])
def test_any_difference_is_found(change, at):
    got = ur.study(recording(change(PLAN)), STOCK)
    assert not got["same as our plan"] and got["first difference at message"] == at


def test_a_missing_answer_is_found():
    assert not ur.study(recording(PLAN, lambda n: n != 40), STOCK)["every message but the last answered"]
    silent = ur.study(recording(PLAN, lambda n: False), STOCK)
    assert silent["messages answered"] == 0 and silent["same as our plan"]


def test_a_recording_without_update_mode_is_refused():
    with pytest.raises(uc.CaptureFormatError):
        ur.study(recording(PLAN, pid=0x7077), STOCK)
