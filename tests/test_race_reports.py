"""Race input report decoding, on frames built here from the documented layout."""

import os
import re
import struct
from pathlib import Path

import pytest

from openvelocity import capture, race_reports as rr


def controls_report(length=rr.FULL_LENGTH, buttons=(), **fields):
    data = bytearray(length)
    data[0] = 0x01
    for name, value in fields.items():
        if name in rr.AXES:
            offset, signed = rr.AXES[name]
            struct.pack_into("<h" if signed else "<H", data, offset, value)
        elif name in rr.PADDLES:
            struct.pack_into("<H", data, rr.PADDLES[name], value)
        elif name == "hat":
            data[15] = value
        else:
            data[rr.DIALS[name]] = value
    for number in buttons:
        data[number // 8] |= 1 << (number % 8)
    return bytes(data)


def state_report(ui_state=1, shifter=(0, 0)):
    data = bytearray(rr.FULL_LENGTH)
    data[:5] = bytes([0x67, 0x81, 0x01, 92, 1])
    data[14], data[17], data[22] = 1, 2, ui_state
    data[18:20] = (120).to_bytes(2, "little")
    data[23:25] = bytes([4, 1])
    data[25:27] = bytes(shifter)
    return bytes(data)


def test_axes_use_documented_offsets():
    report = bytearray(rr.FULL_LENGTH)
    report[0] = 1
    report[1:13] = struct.pack("<hhHHHH", -2, 3, 4, 5, 6, 7)
    report[21:25] = struct.pack("<HH", 8, 9)
    raw = rr.decode_controls(bytes(report)).raw
    assert (raw["steering"], raw["throttle"], raw["brake"], raw["clutch"]) == (-2, 5, 6, 7)
    assert (raw["left_paddle"], raw["right_paddle"]) == (8, 9)


@pytest.mark.parametrize("value, scaled", [(-32768, -1.0), (-32767, -1.0), (0, 0.0), (32767, 1.0)])
def test_steering_is_signed_and_centered(value, scaled):
    assert rr.decode_controls(controls_report(steering=value)).scaled["steering"] == scaled


def test_pedals_scale_to_one():
    got = rr.decode_controls(controls_report(throttle=65535, brake=0)).scaled
    assert got["throttle"] == 1.0 and got["brake"] == 0.0


def test_buttons_hat_and_dials():
    got = rr.decode_controls(controls_report(buttons=(128, 132, 163, 305, 402, 430), hat=3, map=7))
    assert got.button_names == ["A", "GEAR_DOWN", "ENGINE", "GEAR_1", "SELECT"]
    assert got.hat == "right" and got.dials["map"] == 7
    assert rr.decode_controls(controls_report(hat=0)).hat is None


@pytest.mark.parametrize("pair, name", [
    ((128, 402), "A"), ((129, 403), "B"), ((130, 404), "X"), ((131, 405), "Y"),
    ((134, 398), "LSB"), ((135, 399), "RSB"), ((136, 400), "LT"), ((137, 401), "RT"), ((138, 392), "RS1-"), ((139, 393), "RS1+"),
    ((140, 394), "RS2-"), ((141, 395), "RS2+"), ((142, 396), "E1-"), ((143, 397), "E1+"),
])
def test_controls_reported_twice_are_named_once(pair, name):
    got = rr.decode_controls(controls_report(buttons=pair))
    assert got.buttons == pair and got.button_names == [name]


def test_constant_bits_outside_known_fields_are_not_buttons():
    data = bytearray(controls_report())
    data[20] |= 0xF0
    data[25:37] = b"\xff" * 12
    assert rr.decode_controls(bytes(data)).buttons == ()


def test_short_report_has_no_dials_or_rim_buttons():
    got = rr.decode_controls(controls_report(length=rr.SHORT_LENGTH, buttons=(305,)))
    assert got.dials is None and got.button_names == ["GEAR_1"]


@pytest.mark.parametrize("report", [b"", b"\x01", b"\x02" + bytes(56), b"\x01" + bytes(55)])
def test_other_reports_are_not_controls(report):
    assert rr.decode_controls(report) is None


def test_state_versions():
    got = rr.decode_state(state_report())
    assert (got.base_version, got.display_version, got.pedals_version) == ("1.92", "1.20", "1.04")
    assert got.shifter_version is None and got.active_slot == 2
    assert rr.decode_state(state_report(ui_state=0)).display_version is None
    assert rr.decode_state(state_report(shifter=(11, 1))).shifter_version == "1.11"


@pytest.mark.parametrize("report", [b"", b"\x67\x81\x01", b"\x67\x81\x10" + bytes(54), controls_report()])
def test_other_reports_are_not_state(report):
    assert rr.decode_state(report) is None


def test_release_version_is_hex():
    assert rr.release_version(0x0192) == "1.92"


def test_local_idle_capture():
    """Owner machine only: OPENVELOCITY_IDLE_CAPTURE points at the private passive-rest.jsonl."""
    path = os.environ.get("OPENVELOCITY_IDLE_CAPTURE")
    if not path:
        pytest.skip("no private idle capture configured")
    frames, errors = capture.parse_jsonl(Path(path).read_text(encoding="utf-8"))
    assert frames and not errors
    states = {rr.decode_state(f.data) for f in frames}
    assert len(states) == 1
    state = states.pop()
    assert (state.base_version, state.display_version, state.pedals_version) == ("1.92", "1.20", "1.04")


def test_settings_are_read_from_the_documented_places():
    """The table in docs/protocol/tuner-report-layouts.md, from the stock Tuner's code (EV-078)."""
    text = (Path(__file__).parents[1] / "docs/protocol/tuner-report-layouts.md").read_text(encoding="utf-8")
    documented = {}
    for row in text.split("**Page 1.**")[1].split("**Page 3.**")[0].splitlines():
        cells = [c.strip() for c in row.split("|")[1:-1]]
        for places, words in zip(cells[::2], cells[1::2]):
            if re.fullmatch(r"\d+(, \d+)*", places):
                numbers, names = [int(n) for n in places.split(", ")], words.lower().split(", ")
                last = names[-1].split()[-1]  # "Clutch, brake, throttle deadzone"
                for number, name in zip(numbers, names + [""] * len(numbers)):
                    documented[number] = name if last in name or len(numbers) < 3 else f"{name} {last}"
    word = {"strength": "strength", "damping": "dampening", "tuning_custom": "custom tuning", "strength_custom": "custom strength",
            "spring_custom": "custom spring", "damping_custom": "custom dampening", "output_style": "telemetry output style",
            "rpm_indicator": "telemetry rpm indicator", "screen_timeout": "dimming timeout"}
    for name, place in rr.SETTINGS.items():
        assert documented[place] == word.get(name, name.replace("_", " ")), (name, place)
