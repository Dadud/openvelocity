"""Tests for the companion web app: pure handlers, reader thread, server smoke."""
import http.client
import json
import struct
import threading

import pytest

from openvelocity import companion, race_reports, wheel
from openvelocity.writer import SimulatorTransport  # reuse: no write APIs in tests


def controls_report(steering=-5000, throttle=12000) -> bytes:
    report = bytearray(race_reports.FULL_LENGTH)
    report[0] = race_reports.CONTROLS_ID
    struct.pack_into("<h", report, 1, steering)
    struct.pack_into("<H", report, 7, throttle)
    return bytes(report)


def state_report() -> bytes:
    return b"\x67\x81\x01" + bytes(26)


def test_latest_records_controls_and_changes():
    latest = companion.Latest()
    latest.record({"t": 0.0, "raw": {}, "scaled": {"steering": -0.5}, "hat": None,
                   "buttons": [130], "dials": None})
    latest.record({"t": 1.0, "text": "profile slot 1 -> 2", "slot": 2})
    snap = latest.snapshot()
    assert snap["controls"]["scaled"]["steering"] == -0.5
    assert snap["changes"] == ["profile slot 1 -> 2"]


def test_reader_thread_decodes_reports_into_state():
    latest = companion.Latest()
    reader = companion.ReaderThread(iter([(0.0, controls_report()),
                                          (0.1, state_report()),
                                          (0.2, None)]), latest)
    reader.run()  # no device, no network
    snap = latest.snapshot()
    assert snap["controls"]["scaled"]["steering"] == pytest.approx(-5000 / 32768, abs=1e-3)
    assert any("base" in c for c in snap["changes"])


def test_handle_routes():
    latest = companion.Latest()
    app = companion.Companion(latest, info_fn=lambda: {"base": "1.92"},
                              health_fn=lambda _archive: {"ok": True})
    status, ctype, body = app.handle("/")
    assert status == 200 and "Live controls" in body.decode()
    status, body = app.handle("/api/info")[0], app.handle("/api/info")[2]
    assert status == 200 and json.loads(body)["base"] == "1.92"
    assert app.handle("/nope")[0] == 404


def test_health_and_info_errors_return_503():
    def boom(_archive=None):
        raise wheel.WheelError("no wheel")
    app = companion.Companion(companion.Latest(), info_fn=boom, health_fn=boom)
    assert app.handle("/api/info")[0] == 503
    assert app.handle("/api/health")[0] == 503


def test_dash_route_serves_png_or_404(tmp_path):
    missing = companion.Companion(companion.Latest(), info_fn=lambda: {},
                                  health_fn=lambda _a: {}, dash_png=tmp_path / "nope.png")
    assert missing.handle("/dash.png")[0] == 404
    png = tmp_path / "dash.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 16)
    ok = companion.Companion(companion.Latest(), info_fn=lambda: {},
                             health_fn=lambda _a: {}, dash_png=png)
    status, ctype, body = ok.handle("/dash.png")
    assert status == 200 and ctype == "image/png" and body.startswith(b"\x89PNG")


def test_server_smoke():
    app = companion.Companion(companion.Latest(), info_fn=lambda: {"base": "1.92"},
                              health_fn=lambda _a: {"ok": True})
    server = companion.make_server(app, "127.0.0.1", 0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/api/info")
        response = conn.getresponse()
        assert response.status == 200
        assert json.loads(response.read())["base"] == "1.92"
        conn.close()
    finally:
        server.shutdown()
        server.server_close()


def test_settings_changes_flow_through_the_reader():
    latest = companion.Latest()
    page = bytearray(b"\x67\x81\xe0\x02\x01" + b"\x00" * 50)
    struct.pack_into("<H", page, 5, 900)  # rotation
    page[41] = 5  # a settings byte the decoder names
    reader = companion.ReaderThread(iter([(0.0, bytes(page)), (0.1, None)]), latest)
    reader.run()
    snap = latest.snapshot()
    assert snap["controls"] is None
    assert snap["changes"], "settings page should surface as a change"


def test_without_a_wheel_there_is_no_force_to_show():
    app = companion.Companion(companion.Latest(), info_fn=dict, health_fn=lambda _a: {})
    assert json.loads(app.handle("/api/force")[2]) == {"force": None}  # no wheel, no number
