"""Our firmware's spare buttons and media keys, as the companion reads them.

The bit positions and key order are checked against the HID report descriptor in
openfw/main/usb.c and the public HID Usage Tables (consumer page), not against
race_reports itself. No compiler or device needed.
"""
import re
import sys
from pathlib import Path

import pytest

from openvelocity import companion, race_reports as rr, settings, wheel
from test_race_reports import controls_report

USB_C = Path(__file__).resolve().parents[1] / "openfw" / "main" / "usb.c"
# HID Usage Tables 1.4, consumer page (0x0C).
CONSUMER = {0xE9: "volume_up", 0xEA: "volume_down", 0xE2: "mute", 0xCD: "play_pause",
            0xB5: "next_track", 0xB6: "previous_track"}


def _tokens(text: str, names: dict[str, int]) -> list[int]:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"PHYSICAL\((\w+),\s*(\w+)\)",
                  lambda m: f"0x35, {m[1]}, 0x46, {int(m[2], 0) & 255}, {int(m[2], 0) >> 8}", text)
    return [names[t] if t in names else int(t, 0) for t in (t.strip() for t in text.split(",")) if t]


def _inputs(data: list[int]) -> dict[tuple[int, int], int]:
    """(usage page, usage) -> bit in its report, counting the report ID byte, for every input item."""
    out, page, size, count, report_bits = {}, 0, 0, 0, 0
    usages, low, high, pos = [], None, None, 0
    while pos < len(data):
        prefix = data[pos]
        n = (0, 1, 2, 4)[prefix & 3]
        value = sum(b << 8 * i for i, b in enumerate(data[pos + 1:pos + 1 + n]))
        kind, tag = prefix >> 2 & 3, prefix >> 4
        pos += 1 + n
        if kind == 1:
            if tag == 0:
                page = value
            elif tag == 7:
                size = value
            elif tag == 9:
                count = value
            elif tag == 8:
                report_bits = 8
        elif kind == 2:
            if tag == 0:
                usages.append(value)
            elif tag == 1:
                low = value
            elif tag == 2:
                high = value
        elif kind == 0:
            if tag == 8 and not value & 1:  # an input item that carries data
                listed = usages or (list(range(low, high + 1)) if low is not None else [])
                for i in range(count):
                    if i < len(listed):
                        out[(page, listed[i])] = report_bits + i * size
            if tag == 8:
                report_bits += size * count
            usages, low, high = [], None, None
    return out


@pytest.fixture(scope="module")
def descriptor():
    text = USB_C.read_text()
    body = text[text.index("report_descriptor[] = {"):]
    body = body[body.index("{") + 1:body.index("};")]
    controls = body[:body.index("0x85, COMMAND_REPORT")]
    media = body[body.index("/* Media keys"):]
    return (_inputs(_tokens(controls, {"CONTROL_REPORT": rr.CONTROLS_ID})),
            _inputs(_tokens(media, {"MEDIA_REPORT": rr.MEDIA_ID})))


def test_game_buttons_sit_where_the_descriptor_puts_them(descriptor):
    buttons = {usage: bit for (page, usage), bit in descriptor[0].items() if page == 9}
    assert sorted(buttons) == list(range(1, settings.GAME_BUTTONS + 1))
    assert all(rr.open_button_bit(n) == bit for n, bit in buttons.items())
    with pytest.raises(ValueError):
        rr.open_button_bit(settings.GAME_BUTTONS + 1)


def test_media_keys_come_in_the_descriptor_order(descriptor):
    keys = {bit - 8: CONSUMER[usage] for (page, usage), bit in descriptor[1].items() if page == 0x0C}
    assert [keys[i] for i in range(len(keys))] == list(rr.MEDIA_KEYS)
    assert rr.MEDIA_KEYS == tuple(settings.MEDIA)  # the settings list them in the same order


def test_spare_buttons_get_names_on_our_firmware_only():
    first, last = rr.open_button_bit(101), rr.open_button_bit(116)
    controls = rr.decode_controls(controls_report(buttons=(128, first, last)))
    assert controls.button_names == ["A", f"#{first}", f"#{last}"]  # stock names nothing there
    assert rr.open_button_names(controls) == ["A", "SPARE1", "SPARE16"]
    dial = rr.decode_controls(controls_report(buttons=(297, 298)))
    assert rr.open_button_names(dial) == ["E2-", "E2+"]  # as the owner saw them on the wheel (EV-379)


@pytest.mark.parametrize("value, keys", [(0, ()), (1, ("volume_up",)), (4, ("mute",)),
                                         (0b100001, ("volume_up", "previous_track"))])
def test_media_report(value, keys):
    assert rr.decode_media(bytes([rr.MEDIA_ID, value])) == keys


@pytest.mark.parametrize("report", [b"\x4e\x40", b"\x4e\x80", b"\x4e", b"\x4e\x00\x00", b"\x01\x01", b""])
def test_other_reports_are_not_media(report):
    assert rr.decode_media(report) is None


def test_companion_shows_spare_buttons_and_media_keys():
    latest = companion.Latest()
    spare = controls_report(buttons=(rr.open_button_bit(101),))
    companion.ReaderThread(iter([(0.0, spare), (0.1, bytes([rr.MEDIA_ID, 4]))]), latest, ours=True).run()
    snap = latest.snapshot()
    assert snap["controls"]["buttons"] == ["SPARE1"] and snap["media"] == ["mute"]
    companion.ReaderThread(iter([(0.2, bytes([rr.MEDIA_ID, 0]))]), latest).run()
    assert latest.snapshot()["media"] == []
    stock = companion.Latest()
    companion.ReaderThread(iter([(0.0, spare)]), stock).run()
    assert stock.snapshot()["controls"]["buttons"] == [f"#{rr.open_button_bit(101)}"]


def test_a_failing_media_reader_leaves_the_controls_showing():
    def fails():
        yield 0.0, bytes([rr.MEDIA_ID, 1])
        raise wheel.WheelError("access denied")

    latest = companion.Latest()
    companion.ReaderThread(fails(), latest, ours=True, extra=True).run()
    snap = latest.snapshot()
    assert snap["error"] is None and snap["media"] == []
    assert snap["changes"] == ["media keys can't be shown: access denied"]


class FakeHid:
    """Our firmware's two collections, as Windows lists them."""

    def __init__(self, consumer_paths=1):
        self.paths = ["joy"] + [f"media{i}" for i in range(consumer_paths)]

    def hid_device_paths(self, vid, pid):
        return list(self.paths)

    def query_caps(self, path):
        page, usage, length = ("0x0001 (Generic Desktop)", "0x0004", 57) if path == "joy" else \
            ("0x000C (Consumer)", "0x0001", 2)
        return {"attributes": {"version_number": 0x0010},
                "caps": {"usage_page": page, "usage": usage, "input_report_byte_length": length}}


@pytest.mark.parametrize("platform, program, paths, expected", [
    ("win32", "OpenVelocity", 1, "media0"),
    ("win32", "OpenVelocity", 2, None),    # two wheels' worth: don't guess
    ("win32", "stock", 1, None),           # stock has no media keys
    ("linux", "OpenVelocity", 1, None),    # hidraw already delivers them on the wheel's path
])
def test_media_path(monkeypatch, platform, program, paths, expected):
    monkeypatch.setattr(wheel, "_platform", lambda: FakeHid(paths))
    monkeypatch.setattr(sys, "platform", platform)
    found = wheel.Wheel("joy", 0x0001, "0.1.0", 57, program, 0x1209)
    assert wheel.media_path(found) == expected
