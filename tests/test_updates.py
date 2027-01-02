"""The app's firmware page, and its way to the settings of a real wheel. On made-up wheels: nothing here can reach a device."""
from dataclasses import replace
import json
import os
import subprocess
import sys
import urllib.error

import pytest
from test_installer import PACKAGE, named
from test_package import parts
from test_real_link import OURS_USB, STOCK_USB

from openvelocity import companion, identity, installer, package, real_link, screen_update, updates, wheel
from openvelocity import settings as fmt
from openvelocity.installer import GONE, OURS, RUNNING, STOCK, InstallError, Seen, fingerprint
from openvelocity.open_wheel import SettingsStore

PROGRAM = named((0, 1, 3))
WHEEL = replace(OURS_USB, release=0x0013)


# -- the firmware page ----------------------------------------------------------------------------


class Window:
    def __init__(self):
        self.opened, self.is_open = [], False

    def __call__(self, arguments):
        self.opened.append(arguments)
        self.is_open = True
        return self

    def open(self):
        return self.is_open


@pytest.fixture
def page(tmp_path, monkeypatch):
    monkeypatch.setattr(installer, "APPROVED", {"stock": fingerprint(PACKAGE.data), "ours": fingerprint(PROGRAM)})
    monkeypatch.setattr(installer, "PEDALS_APPROVED", {"stock": fingerprint(b"stock pedals"), "ours": fingerprint(parts()["pedals.bin"])})
    monkeypatch.setattr(installer, "PANEL_APPROVED", fingerprint(parts()["panel.bin"]))
    monkeypatch.setitem(screen_update.APPROVED, "pictures", fingerprint(parts()["screen-pictures.icl"]))
    monkeypatch.setattr(installer, "RADIO_APPROVED", fingerprint(parts()["radio.bin"]))
    (tmp_path / "stock").mkdir()
    (tmp_path / "stock" / installer.PEDALS_FILE).write_bytes(b"stock pedals")
    (tmp_path / "stock" / installer.STOCK_FILE).write_bytes(PACKAGE.data)
    (tmp_path / "x.ovfw").write_bytes(package.make({**parts(), "main.bin": PROGRAM}))
    window = Window()
    made = updates.Updates(tmp_path / "x.ovfw", tmp_path / "notes", lambda: Seen(RUNNING, STOCK, "1.92"),
                           [tmp_path / "stock" / installer.STOCK_FILE], window, lambda: True)
    return made, window, tmp_path


def app(made):
    return companion.Companion(companion.Latest(), info_fn=dict, health_fn=lambda _a: {}, updates=made)


def test_the_page_says_what_is_there_and_keeps_the_motor_locked(page):
    status, _, body = app(page[0]).handle("/api/firmware")
    told = json.loads(body)
    assert status == 200 and told["wheel"]["program"] == STOCK and not told["problems"] and not told["busy"]
    assert {p["name"]: p["state"] for p in told["parts"]} == {
        "main.bin": "can be installed", "panel.bin": "can be installed", "radio.bin": "can be installed", "pedals.bin": "can be installed", "rim.bin": "not yet",
        "motor.bin": "locked"}


def test_a_press_starts_the_tool_once(page):
    made, window, folder = page
    status, _, _ = app(made).post("/api/firmware", b'{"goal": "ours"}')
    assert status == 200 and len(window.opened) == 1
    script, goal, file, *rest = window.opened[0]
    assert script == str(updates.WINDOW) and goal == "ours" and file.endswith("x.ovfw") and "--write" in rest
    status, _, body = app(made).post("/api/firmware", b'{"goal": "stock"}')   # one at a time
    assert status == 409 and "already running" in json.loads(body)["error"] and len(window.opened) == 1
    made.look = lambda: pytest.fail("the app must leave the wheel alone now")
    assert made.state()["busy"]


@pytest.mark.parametrize("goal", ["motor", "marked", "", None, "ours --write"])
def test_nothing_else_can_be_asked_for(page, goal):
    status, _, _ = app(page[0]).post("/api/firmware", json.dumps({"goal": goal}).encode())
    assert status == 409 and not page[1].opened


@pytest.mark.parametrize("wrong", ["no stock", "other stock", "damaged file", "other build", "no file", "no recorder"])
def test_it_does_not_start_without_everything_in_place(page, wrong, monkeypatch):
    made, window, folder = page
    stock, file = folder / "stock" / installer.STOCK_FILE, folder / "x.ovfw"
    if wrong == "no stock":
        stock.unlink()
    elif wrong == "other stock":
        stock.write_bytes(PACKAGE.data[:-1] + b"?")
    elif wrong == "damaged file":
        file.write_bytes(file.read_bytes()[:-400])
    elif wrong == "other build":
        file.write_bytes(package.make({**parts(), "main.bin": named((0, 1, 4))}))
    elif wrong == "no file":
        made.firmware = None
    else:
        made._recorder = lambda: False
    assert len(made.state()["problems"]) == 1
    with pytest.raises(updates.UpdateProblem):
        made.start("ours")
    assert not window.opened


def test_the_pedals_have_their_own_part_and_their_own_way_back(page):
    made, window, folder = page
    made.looks["pedals"] = lambda: Seen(RUNNING, STOCK, "1.04")
    assert made.state()["pedals"] == {"state": RUNNING, "program": STOCK, "version": "1.04", "build": "", "unfinished": False, "problems": []}
    (folder / "stock" / installer.PEDALS_FILE).write_bytes(b"another")
    told = made.state()
    assert len(told["pedals"]["problems"]) == 1 and not told["problems"]           # the wheel can still be updated
    assert app(made).post("/api/firmware", b'{"goal": "ours", "part": "pedals"}')[0] == 409 and not window.opened
    (folder / "stock" / installer.PEDALS_FILE).write_bytes(b"stock pedals")
    made.looks["rim"] = lambda: Seen(RUNNING, STOCK, "1.02")
    assert made.state()["rim"]["version"] == "1.02"
    for part in ("motor", "rim", "", None):
        assert app(made).post("/api/firmware", json.dumps({"goal": "ours", "part": part}).encode())[0] == 409
    assert app(made).post("/api/firmware", b'{"goal": "ours", "part": "pedals"}')[0] == 200
    (opened,) = window.opened
    assert opened[-2:] == ["--part", "pedals"] and opened[opened.index("--stock") + 1].endswith(installer.PEDALS_FILE)


def test_it_sees_the_helper_also_after_the_app_was_started_again(page):
    made, window, folder = page
    (folder / "notes").mkdir()
    file = folder / "notes" / installer.HOW_FAR
    file.write_text('{"part": 0.5, "code": null}')
    made.look = lambda: pytest.fail("the app must leave the wheel alone now")
    assert made.state()["busy"] and made.state()["change"]["part"] == 0.5
    with pytest.raises(updates.UpdateProblem):
        made.start("ours")
    file.write_text("")   # caught while it writes
    assert made.busy
    os.utime(file, (1, 1))   # the helper died
    assert not made.busy
    made.look = lambda: Seen(RUNNING, STOCK, "1.92")
    file.write_text('{"part": 1.0, "code": 0}')
    assert not made.busy and made.state()["change"]["code"] == 0
    made.start("ours")
    assert made.state()["change"]["code"] is None, "the last result must not pass for this one's"


def test_no_to_windows_starts_nothing(page):
    def no(_arguments):
        raise updates.UpdateProblem("You said no")
    page[0]._open = no
    assert app(page[0]).post("/api/firmware", b'{"goal": "ours"}')[0] == 409 and not page[0].busy


def test_a_wheel_that_can_not_be_read_is_a_message(page):
    def look():
        raise InstallError("Found 2 wheels.")
    page[0].look = look
    assert page[0].state()["wheel"] == {"state": "problem", "problem": "Found 2 wheels.", "unfinished": False, "joins": False}
    page[0].look = lambda: Seen(GONE)
    assert page[0].state()["wheel"]["state"] == GONE


def test_the_window_starts_by_its_path_and_refuses_without_a_person(tmp_path):
    """Started as Windows does, from another folder. Nobody is at the keyboard, so it has to stop."""
    done = subprocess.run([sys.executable, str(updates.WINDOW), "ours", "x.ovfw", "--write", "--notes", str(tmp_path)],
                          cwd=tmp_path, input="\n", capture_output=True, text=True, timeout=60)
    assert done.returncode == 1 and "needs a person" in done.stdout + done.stderr


def test_what_the_tool_says_is_kept_for_the_page(page):
    made, _, folder = page
    (folder / "notes").mkdir()
    say = real_link.told(folder / "notes" / installer.PROGRESS)
    say('{"long": "list"}')
    say("Writing OpenVelocity, try 1.")
    assert made.state()["progress"] == ["Writing OpenVelocity, try 1."]


# -- settings of a real wheel -----------------------------------------------------------------------


class Bus:
    def __init__(self, usb=WHEEL):
        self.found, self.kept, self.sent = [(usb, "p")], fmt.Settings().encode(), []
        self.name = identity.Firmware((0, 1, 3), test_build=True).encode()
        self.takes = True

    def devices(self):
        return self.found

    def feature(self, path, report, length):
        assert path == "p" and length == 113
        return {identity.REPORT_ID: self.name.ljust(113, b"\0"), fmt.REPORT_ID: bytes([fmt.REPORT_ID]) + self.kept}[report]

    def set_feature(self, path, data):
        self.sent.append(data)
        if self.takes:
            self.kept = data[1:]
        return self.takes


DIMMER = replace(fmt.Settings(), brightness=50)


def test_settings_reach_our_wheel_and_read_back():
    bus = Bus()
    store = SettingsStore(real_link.WheelSettings(bus))
    firmware, now = store.load()
    assert str(firmware).startswith("OpenVelocity 0.1.3") and not store.simulated
    assert store.save(DIMMER, now) == DIMMER and bus.sent == [bytes([fmt.REPORT_ID]) + DIMMER.encode()]


@pytest.mark.parametrize("usb", [STOCK_USB, replace(STOCK_USB, product=0x7078), replace(WHEEL, input_length=9), replace(WHEEL, release=0x0014)])
def test_any_other_wheel_gets_nothing(usb):
    bus = Bus(usb)
    with pytest.raises(identity.NotOurs):
        SettingsStore(real_link.WheelSettings(bus)).save(DIMMER, fmt.Settings())
    assert not bus.sent


def test_a_wheel_swapped_for_stock_just_before_gets_nothing():
    bus = Bus()
    link = real_link.WheelSettings(bus)
    bus.found = [(STOCK_USB, "p")]
    with pytest.raises(identity.NotOurs, match="stock"):
        link.write(DIMMER.encode())
    bus.found = [(WHEEL, "p"), (WHEEL, "q")]
    with pytest.raises(identity.NotOurs, match="two"):
        link.write(DIMMER.encode())
    assert not bus.sent


def test_only_the_settings_report_gets_through():
    bus = Bus()
    for bad in (b"", bytes(112), fmt.Settings().encode()[:-1], fmt.Settings().encode() + b"\0"):
        with pytest.raises(fmt.SettingsError):
            real_link.WheelSettings(bus).write(bad)
    assert not bus.sent


# -- listening for as long as the app runs --------------------------------------------------------------


def test_the_app_finds_the_wheel_again(monkeypatch):
    from test_companion import controls_report
    finds = iter([wheel.WheelError("no wheel"), wheel.Wheel("p", 0x7077, "1.92", 57), wheel.WheelError("gone"),
                  wheel.Wheel("p", 1, "0.1.3", 57, "OpenVelocity", 0x1209)])
    seen, latest = [], companion.Latest()

    def find():
        seen.append(latest.snapshot())
        one = next(finds, None)
        if one is None:
            follower.stop()
            raise wheel.WheelError("end")
        if isinstance(one, Exception):
            raise one
        return one

    def reports(found, timeout_ms):
        yield 0.0, controls_report()
        raise wheel.WheelError("unplugged")
    monkeypatch.setattr(wheel, "find_wheel", find)
    monkeypatch.setattr(wheel, "read_reports", reports)
    monkeypatch.setattr(wheel, "media_path", lambda _found: None)
    follower = companion.Follower(latest, every=0.001)
    follower.start()
    follower.join(10)
    assert [s["error"] for s in seen] == [None, "no wheel", "unplugged", "gone", "unplugged"] and seen[2]["controls"] and seen[4]["controls"]


def test_it_lets_go_of_the_wheel_during_an_update(monkeypatch):
    monkeypatch.setattr(wheel, "find_wheel", lambda: pytest.fail("the update has the wheel"))
    latest = companion.Latest()
    follower = companion.Follower(latest, lambda: follower.stop() or True, every=0.001)
    follower.run()
    assert "updated" in latest.snapshot()["error"]


# -- the folder people get ----------------------------------------------------------------------------


@pytest.fixture
def folder(page):
    sys.path.insert(0, str(updates.WINDOW.parents[2] / "tools"))
    import build_app
    import make_release
    app = page[2] / "built"
    build_app.ours(app / "app")
    (app / "OpenVelocity.exe").write_bytes(b"MZ")
    for name, data in make_release.files((page[2] / "x.ovfw").read_bytes(), app).items():
        path = page[2] / "out" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return page[2] / "out"


def test_the_folder_holds_what_the_app_needs_and_nothing_of_the_makers(folder):
    names = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
    assert {"OpenVelocity.exe", "Read me first.txt", "LICENSE", "firmware/openvelocity-0.1.3.ovfw", "app/openvelocity/cli.py"} <= names
    assert not any(n.endswith(".bin") or "vwheel" in n for n in names)
    code = ("import sys; sys.path.insert(0, sys.argv[1]); from openvelocity import cli, companion, desktop, updates, real_link, health, wheel_info; "
            "assert sys.argv[1] in cli.__file__")
    subprocess.run([sys.executable, "-I", "-c", code, str(folder / "app")], check=True, timeout=60)


@pytest.mark.skipif(sys.platform != "win32", reason="needs Windows")
def test_windows_opens_the_window_as_administrator(tmp_path):
    """The build machine has no question to answer, so this shows that the call works, not the question."""
    import time
    (tmp_path / "a b.py").write_text("import sys, time, pathlib\npathlib.Path(sys.argv[1]).write_text(sys.argv[2])\ntime.sleep(3)\n")
    window = updates.open_window([str(tmp_path / "a b.py"), str(tmp_path / "told here.txt"), "two words"])
    assert window.open()
    for _ in range(60):
        if not window.open():
            break
        time.sleep(0.5)
    assert not window.open() and (tmp_path / "told here.txt").read_text() == "two words"


def test_the_panel_has_its_own_part_and_uses_the_wheels_way_back(page, monkeypatch):
    made, window, folder = page
    made.start("ours", "panel")
    assert window.opened[0][-2:] == ["--part", "panel"] and str(folder / "stock" / installer.STOCK_FILE) in window.opened[0]
    monkeypatch.setattr(installer, "PANEL_APPROVED", "0" * 64)
    other = updates.Updates(made.firmware, made.notes, made.look, made.places, Window(), lambda: True)
    with pytest.raises(updates.UpdateProblem, match="isn't the one"):
        other.start("ours")


def test_one_button_takes_every_chip_it_can(page):
    """From stock, the panel and the radio join. From ours only the main chip (EV-397). An unfinished update is finished first."""
    made, window, _ = page
    assert made._next() == "chips" and made.state()["wheel"]["joins"]
    made.look = lambda: Seen(RUNNING, installer.OURS, "0.1.4")
    assert made._next() == "wheel" and not made.state()["wheel"]["joins"]
    made.notes.mkdir(exist_ok=True)
    note = made.notes / updates.PARTS["wheel"]
    for part, wanted in (("main", "wheel"), ("chips", "chips")):
        installer.Note(installer.OURS, "a", "b", part=part).write(note)
        made.look = lambda: Seen(installer.UPDATING)
        assert made._next() == wanted
    made.look = lambda: Seen(RUNNING, installer.OURS, "0.1.4")   # it was refused, and something else came after
    assert made._next() == "wheel"


def test_the_screen_needs_the_owners_page_files_and_its_steps_in_order(page, monkeypatch):
    made, window, folder = page
    assert made.state()["screen"]["problems"] and not made.state()["problems"]
    status, _, body = app(made).post("/api/firmware", b'{"goal": "ours", "part": "screen-pictures"}')
    assert status == 409 and "14ShowFile.bin" in json.loads(body)["error"] and not window.opened
    monkeypatch.setattr(installer, "SCREEN_APPROVED", {"14ShowFile.bin": fingerprint(b"pages"), "22_Config.bin": fingerprint(b"start")})
    for name, data in (("a copy (1).bin", b"pages"), ("22_Config.bin", b"start")):   # known by what is in them
        (folder / name).write_bytes(data)
        made.add_stock(folder / name)
    assert made.state()["screen"] == {"problems": [], "pictures": False}
    assert app(made).post("/api/firmware", b'{"goal": "stock", "part": "screen-pages"}')[0] == 409   # the Tuner does that
    assert app(made).post("/api/firmware", b'{"goal": "ours", "part": "screen-pictures"}')[0] == 200
    assert window.opened[0][-1] == "screen-pictures" and window.opened[0][4].endswith("14ShowFile.bin")
    (folder / "notes" / installer.SCREEN_NOTE).write_text(json.dumps({"pictures": screen_update.APPROVED["pictures"]}))
    assert made.state()["screen"]["pictures"]
