"""The companion's settings page: files, the server's checks, and the compiled firmware behind it."""
import http.client
import json
import sys
import threading
from dataclasses import replace

import pytest

from openvelocity import cli, companion, wheel as wheels
from openvelocity import settings as fmt
from openvelocity.open_wheel import SettingsStore, SimulatedWheel
from openvelocity.settings import Bind, ScreenJobs, Settings, Way, Ways
from test_companion import controls_report
from test_main_firmware import image, ready  # noqa: F401
from test_main_menu import wheel  # noqa: F401

NEW = replace(Settings(), active=2, brightness=50, power_tap="button_102", ways=Ways(Way("x", ScreenJobs(back="none"))),
              binds=(Bind("y", "usual", "mute"), Bind("lsb", "button_101"))).with_profile(2, force=40)


def app_for(link):
    return companion.Companion(companion.Latest(), info_fn=dict, health_fn=lambda _a: {}, settings=SettingsStore(link))


def get(app):
    status, _, body = app.handle("/api/settings")
    assert status == 200
    return json.loads(body)["settings"]


def post(app, new, expected=None, path="/api/settings"):
    status, _, body = app.post(path, json.dumps({"settings": new, "expected": expected}).encode())
    return status, json.loads(body)


def test_settings_as_plain_values():
    assert fmt.from_dict(json.loads(json.dumps(fmt.to_dict(NEW)))) == NEW
    good = fmt.to_dict(NEW)
    way = good["ways"]["long"]
    bad = [None, [], {}, {**good, "extra": 1}, {**good, "version": 1}, {**good, "version": True}, {**good, "active": 4},
           {**good, "active": "1"}, {**good, "brightness": 50.0}, {**good, "profiles": good["profiles"][:3]},
           {**good, "profiles": 4}, {**good, "profiles": [1] * 4}, {**good, "power_tap": "usual"}, {**good, "power_tap": 3},
           {**good, "profiles": [{**good["profiles"][0], "force": 101}] + good["profiles"][1:]},
           {**good, "ways": {}}, {**good, "ways": {**good["ways"], "double": way}},
           *({**good, "ways": {**good["ways"], "long": {**way, "opener": o}}} for o in ("t1", "e1_left", "up", "nope", 3, None)),
           *({**good, "ways": {**good["ways"], "long": {**way, "jobs": {**way["jobs"], "next": n}}}}
             for n in ("up", "x", "t1", "nope", 3, [])),
           *({**good, "binds": b} for b in (
               4, [1], [{"control": "y"}], [good["binds"][0]] * 2, [good["binds"][0]] * 17,
               *([{"control": c, "press": p, "long_press": h}] for c, p, h in (
                   ("none", "mute", "none"), ("y", "usual", "none"), ("y", "mute", "usual"), ("y", "button_125", "none"),
                   ("e1_left", "mute", "mute"), ("t1", "mute", "mute"), ("x", "mute", "mute"), ("nope", "mute", "none"),
                   ("y", 5, "none"), ("y", [], "none")))))]
    for data in bad:
        with pytest.raises(fmt.SettingsError):
            fmt.from_dict(data)
    toggled = replace(NEW, ways=replace(NEW.ways, toggle=Way("t1")), binds=(Bind("t1", "mute"),))
    with pytest.raises(fmt.SettingsError):
        toggled.check()
    assert len(fmt.CONTROLS) == 38 and fmt.CONTROLS["guide"] == 37 and len(fmt.JOBS) == 1 + 124 + 6


def test_save_and_read_back():
    app = app_for(SimulatedWheel())
    start = get(app)
    assert post(app, fmt.to_dict(NEW), start) == (200, {"settings": fmt.to_dict(NEW)}) and get(app) == fmt.to_dict(NEW)
    status, body = post(app, start, start)  # someone changed it since
    assert status == 409 and body["settings"] == fmt.to_dict(NEW) and get(app) == fmt.to_dict(NEW)
    assert post(app, {**start, "active": 9}, get(app))[0] == 400
    assert post(app, start, None)[0] == 400 and get(app) == fmt.to_dict(NEW)
    assert post(app, start, path="/api/settings/check") == (200, {"settings": start}) and get(app) == fmt.to_dict(NEW)
    for junk in (b"", b"[]", b"{", b"\xff", b"[" * 5000):
        assert app.post("/api/settings", junk)[0] == 400
    assert app.post("/api/state", b"{}")[0] == 404


@pytest.mark.parametrize("trouble", ["refuses", "forgets"])
def test_a_wheel_that_does_not_save_is_noticed(trouble):
    class Bad(SimulatedWheel):
        def write(self, data):
            return trouble == "forgets"

    app = app_for(Bad())
    assert post(app, fmt.to_dict(NEW), get(app))[0] == 502


def test_without_the_open_firmware():
    app = companion.Companion(companion.Latest(), info_fn=dict, health_fn=lambda _a: {})
    assert app.handle("/api/settings")[0] == 503 and post(app, fmt.to_dict(NEW), fmt.to_dict(NEW))[0] == 503
    assert app.handle("/settings")[0] == 200


def test_the_real_firmware_behind_the_app(wheel):  # noqa: F811
    class Link(SimulatedWheel):
        def read(self):
            return wheel.read().encode()

        def write(self, data):
            return wheel.write(data)

    app = app_for(Link())
    start = get(app)
    assert start == fmt.to_dict(Settings())
    assert post(app, fmt.to_dict(NEW), start)[0] == 200 and wheel.read() == NEW
    wheel.settle()
    assert wheel.settings[-1][7] == 40
    wheel.screen(b"\4\0\0")  # the new button opens the menu
    assert wheel.panel.page == 50
    wheel.turn(1)  # changed on the wheel: the app sees it, and won't overwrite it unasked
    assert get(app)["profiles"][2]["force"] == 41 and post(app, start, fmt.to_dict(NEW))[0] == 409
    wheel.run(20, b"\x80\0\0")
    assert wheel.b.report()[53] & 0x40 and wheel.panel.page == 50  # SELECT is an ordinary button now


@pytest.fixture
def server():
    made = companion.make_server(app_for(SimulatedWheel()), "127.0.0.1", 0)
    threading.Thread(target=made.serve_forever, daemon=True).start()
    yield made.server_address[1]
    made.shutdown()
    made.server_close()


def ask(port, method, path, body=None, **headers):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request(method, path, body, {k.replace("_", "-"): v for k, v in headers.items()})
        got = conn.getresponse()
        return got.status, got.read()
    finally:
        conn.close()


def test_other_sites_cannot_use_the_server(server):
    body = json.dumps({"settings": fmt.to_dict(NEW), "expected": fmt.to_dict(Settings())})
    kind = {"Content_Type": "application/json"}
    assert ask(server, "GET", "/api/settings", Host="evil.example")[0] == 403
    assert ask(server, "GET", "/api/settings", Origin="http://evil.example")[0] == 403
    assert ask(server, "POST", "/api/settings", body, Origin="http://evil.example", **kind)[0] == 403
    assert ask(server, "POST", "/api/settings", body, Origin="null", **kind)[0] == 403
    assert ask(server, "POST", "/api/settings", body, Host=f"evil.example:{server}", **kind)[0] == 403
    assert ask(server, "POST", "/api/settings", body, Content_Type="text/plain")[0] == 415
    assert ask(server, "POST", "/api/settings", body)[0] == 415
    assert ask(server, "POST", "/api/settings", "x" * 20000, **kind)[0] == 413
    assert ask(server, "POST", "/api/settings", "", Content_Length="-1", **kind)[0] == 413
    assert json.loads(ask(server, "GET", "/api/settings")[1])["settings"] == fmt.to_dict(Settings())  # nothing got in
    assert ask(server, "POST", "/api/settings", body, Origin=f"http://127.0.0.1:{server}", **kind)[0] == 200


def test_command_shows_a_connected_wheel(monkeypatch):
    """The reader once got a function instead of reports, so live controls never appeared."""
    seen = {}

    class Server:
        def serve_forever(self):
            for _ in range(200):
                if seen["app"].latest.snapshot()["controls"]:
                    break
                threading.Event().wait(0.01)

        def server_close(self):
            pass

    def reports(_wheel, timeout_ms):
        yield 0.0, controls_report()
        raise wheels.WheelError("unplugged")

    monkeypatch.setattr(wheels, "find_wheel", lambda: wheels.Wheel("p", 0x7077, "1.92", 57))
    monkeypatch.setattr(wheels, "read_reports", reports)
    monkeypatch.setattr(companion, "make_server", lambda app, *_: seen.update(app=app) or Server())
    for flags in ([], ["--simulate"]):
        assert cli.main(["companion", *flags]) == 0
        for _ in range(200):
            if seen["app"].latest.snapshot()["error"]:
                break
            threading.Event().wait(0.01)
        snap = seen["app"].latest.snapshot()
        assert snap["controls"]["scaled"]["steering"] < 0 and snap["error"] == "unplugged"
        assert (seen["app"].settings is not None) == (bool(flags) or sys.platform == "win32")
