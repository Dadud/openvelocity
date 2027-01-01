"""Recordings of an update, made up. The plan they are compared with is the update model's."""
import struct

from openvelocity import update_recording as ur
from openvelocity import usb_capture as uc
from openvelocity.updater_sim import ANSWER, ERASED, MAIN, MIN_PACKAGE_LEN, StockPackage, answer as say, stock_plan

import pytest
from test_usb_capture import pcapng, usbpcap, setup_packet

STOCK = StockPackage(bytes(i * 7 & 255 for i in range(MIN_PACKAGE_LEN + 999)))
PLAN = stock_plan(STOCK)


def recording(sent, answer=lambda n: True, pid=0x7078, pad=0, reply=ANSWER, erased=say(ERASED)):
    descriptor = bytes((0x12, 1)) + bytes(6) + struct.pack("<HH", 0x10F5, pid) + bytes(6)
    packets = [usbpcap(1, 5, 0, 2, setup_packet(0x80, 6, 0x0100), stage=0), usbpcap(1, 5, 0x80, 2, descriptor, completion=True, stage=3)]
    for n, message in enumerate(sent):
        packets.append(usbpcap(10 + n, 5, 0x01, 1, message.ljust(pad, b"\0")))
        if answer(n):
            packets.append(usbpcap(10 + n, 5, 0x81, 1, reply, completion=True))
            if erased and len(message) == 3 and message != PLAN[-1]:
                packets.append(usbpcap(10 + n, 5, 0x81, 1, erased, completion=True))
    return pcapng(packets)


def test_the_expected_update_matches():
    got = ur.study(recording(PLAN), STOCK)
    assert got["same as our plan"] and got[ur.ANSWERED]
    assert got["messages sent"] == len(PLAN) and sum(p["messages"] for p in got["parts"].values()) >= len(PLAN) - 1


def test_filled_up_messages_still_match_and_are_named():
    got = ur.study(recording(PLAN, pad=64), STOCK)
    assert got["same as our plan"] and got["short messages on the wire"] == ["64 bytes, filled with 00"]


@pytest.mark.parametrize("change,at", [
    (lambda p: p[:9] + [p[9][:20] + bytes([p[9][20] ^ 1]) + p[9][21:]] + p[10:], 9), (lambda p: p[:30] + p[31:], 30), (lambda p: p[:-1], len(PLAN) - 1)])
def test_any_difference_is_found(change, at):
    got = ur.study(recording(change(PLAN)), STOCK)
    assert not got["same as our plan"] and got["first difference at message"] == at


def test_blocks_cut_to_the_reports_length_still_match():
    """The loader's own descriptor has room for 63 bytes, and only 61 of a block matter."""
    assert ur.study(recording([p[:63] for p in PLAN]), STOCK)["same as our plan"]
    short = ur.study(recording([p[:60] for p in PLAN]), STOCK)
    assert not short["same as our plan"]


MAIN_ONES = [n for n, p in enumerate(PLAN) if p[1] in (MAIN, MAIN + 1)]


def test_the_second_answer_after_an_erase():
    """Recorded on the owner's wheel, once for each chip (EV-341)."""
    got = ur.study(recording(PLAN), STOCK)
    assert list(got["erase finished after, s"]) == ["radio", "motor", "panel", "main"] and got["messages refused"] == 0
    assert not ur.study(recording(PLAN, erased=None), STOCK)[ur.ANSWERED]
    everywhere = ur.study(recording(PLAN, reply=say(ERASED)), STOCK)   # it says nothing good about a block
    assert not everywhere[ur.ANSWERED] and everywhere["messages refused"] > 10


@pytest.mark.parametrize("reply", [b"\x01\x80\x00", ANSWER[:2] + b"\xfe" + ANSWER[3:], ANSWER[:7]])
def test_an_answer_our_tool_would_not_take_is_found(reply):
    got = ur.study(recording(PLAN, reply=reply, erased=None), STOCK)
    assert not got[ur.ANSWERED] and got["messages refused"] == (len(PLAN) if reply[2] and len(reply) == 8 else 0)


def test_a_missing_answer_is_found():
    for n in (MAIN_ONES[0], MAIN_ONES[7], MAIN_ONES[-1]):
        assert not ur.study(recording(PLAN, lambda i: i != n), STOCK)[ur.ANSWERED]
    silent = ur.study(recording(PLAN, lambda n: False), STOCK)
    assert silent["messages answered"] == 0 and silent["same as our plan"]


def test_a_recording_without_update_mode_is_refused():
    with pytest.raises(uc.CaptureFormatError):
        ur.study(recording(PLAN, pid=0x7077), STOCK)


def test_one_good_answer_short_is_not_enough():
    """The Tuner doesn't wait, so answers may come a message late. One after "finish" can't be told from its own."""
    late = ur.study(recording(PLAN, lambda n: n > MAIN_ONES[0]), STOCK)
    assert late[ur.ANSWERED] is False
    assert late["main chip: messages, good answers, and those after finish"] == [len(MAIN_ONES), len(MAIN_ONES) - 1, 1]
