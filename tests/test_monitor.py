import io
import json

import pytest

from openvelocity import monitor, wheel
from openvelocity.cli import main
from test_race_reports import controls_report, state_report

LEFT = controls_report(steering=-32767, throttle=65535, buttons=(402,), hat=1)
REST = controls_report()
STREAM = [(0.0, None), (0.1, state_report()), (0.2, REST), (0.3, REST), (0.4, LEFT), (9.0, REST)]


def test_updates_skip_heartbeats_timeouts_and_repeats():
    assert [t for t, _ in monitor.updates(STREAM)] == [0.2, 0.4, 9.0]


def test_seconds_limit_applies_even_when_the_wheel_is_silent():
    assert list(monitor.updates([(0.0, None), (1.0, None), (2.0, REST)], seconds=1)) == []


def test_json_lines_hold_raw_and_scaled_values():
    out = io.StringIO()
    assert monitor.run(STREAM, out, as_json=True, seconds=1) == 2
    record = json.loads(out.getvalue().splitlines()[1])
    assert record["raw"]["steering"] == -32767 and record["scaled"]["throttle"] == 1.0
    assert record["buttons"] == ["A"] and record["hat"] == "up"


def test_text_lines():
    out = io.StringIO()
    monitor.run(STREAM[4:5], out)
    assert "steer -100.0%" in out.getvalue() and "thr 100.0%" in out.getvalue()
    out = io.StringIO()
    monitor.run(STREAM[4:5], out, raw=True)
    assert "-32767" in out.getvalue()


def test_dpad_is_shown_once():
    out = io.StringIO()
    monitor.run([(0.0, controls_report(hat=2, buttons=(416, 419, 402)))], out)
    assert out.getvalue().split()[-2:] == ["A", "hat:up-right"]


def test_live_line_always_ends_on_the_last_state():
    out = io.StringIO()
    monitor.run(STREAM[2:5], out, live=True, clock=lambda: 0.0)
    assert "steer -100.0%" in out.getvalue().split("\r")[-1]


def test_ctrl_c_stops_cleanly():
    def interrupted():
        yield 0.1, LEFT
        raise KeyboardInterrupt

    assert monitor.run(interrupted(), io.StringIO(), live=True) == 1


@pytest.fixture
def connected(monkeypatch):
    monkeypatch.setattr(wheel, "find_wheel", lambda: wheel.Wheel("p", 0x7077, "1.92", 57))


def test_command_output_and_exit_codes(connected, monkeypatch, capsys):
    monkeypatch.setattr(wheel, "read_reports", lambda w, timeout_ms: iter(STREAM))
    assert main(["--json", "monitor", "--seconds", "1"]) == 0
    assert len(capsys.readouterr().out.splitlines()) == 2
    monkeypatch.setattr(wheel, "read_reports", lambda w, timeout_ms: iter([(0.0, None)]))
    assert main(["monitor"]) == 1
    assert "no control reports" in capsys.readouterr().err


def test_command_reports_a_missing_wheel(monkeypatch, capsys):
    def missing():
        raise wheel.WheelError("no VelocityOne Race found")

    monkeypatch.setattr(wheel, "find_wheel", missing)
    assert main(["monitor"]) == 2
    with pytest.raises(SystemExit):
        main(["monitor", "--seconds", "0"])


def settings_report(slot, volume):
    data = bytearray(57)
    data[:5] = bytes([0x67, 0x81, 0xE0, slot, 1])
    data[35] = volume
    return bytes(data)


def state_on(slot):
    data = bytearray(state_report())
    data[17] = slot
    return bytes(data)


CHANGES = [(0.0, state_on(0)), (1.0, state_on(1)), (1.1, settings_report(1, 5)), (2.0, state_on(1)),
           (3.0, settings_report(1, 5)), (4.0, settings_report(1, 6))]


def test_profile_and_setting_changes_are_shown_by_name():
    out = io.StringIO()
    assert monitor.run(CHANGES, out) == 3
    lines = out.getvalue().splitlines()
    assert lines[0] == "profile slot 0 -> 1" and lines[2] == "slot 1: game_volume 5 -> 6"
    out = io.StringIO()
    monitor.run(CHANGES, out, as_json=True)
    assert json.loads(out.getvalue().splitlines()[2]) == {"t": 4.0, "slot": 1, "changed": {"game_volume": [5, 6]}}


def test_setting_changes_do_not_overwrite_the_live_line():
    out = io.StringIO()
    monitor.run([(0.0, LEFT), *CHANGES, (5.0, REST)], out, live=True, clock=lambda: 0.0)
    assert "\nprofile slot 0 -> 1\n" in out.getvalue()
    assert "steer   +0.0%" in out.getvalue().split("\r")[-1]


def test_other_profile_pages_and_short_messages_are_ignored():
    page0 = bytearray(settings_report(0, 5))
    page0[4] = 0
    assert list(monitor.updates([(0.0, bytes(page0)), (0.1, settings_report(0, 5)[:40])])) == []
