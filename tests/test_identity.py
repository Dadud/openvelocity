"""How the app recognises our firmware: the rules, the compiled program, and a round trip on the virtual wheel."""
from dataclasses import replace
import json

import pytest

from openvelocity import companion, health, hid_linux, identity, settings as fmt, wheel, wheel_info
from openvelocity.identity import Firmware, NotOurs, Usb, decode, looks_like_ours, recognise
from openvelocity.open_wheel import SettingsStore, SimulatedWheel
from test_companion_settings import NEW, app_for, get, post
from test_main_firmware import board, image, ready  # noqa: F401

OURS = Usb(*identity.STOCK_LOOK, 0x0014, 1, 4, 57, 64, 113)
STOCK = Usb(0x10F5, 0x7077, 0x0192, 1, 4, 57, 64, 5)  # EV-027
FIRMWARE = Firmware((0, 1, 4), True)


def caps(usb):
    return {"attributes": {"version_number": usb.release},
            "caps": {"usage_page": f"0x{usb.usage_page:04X} (Generic Desktop)", "usage": f"0x{usb.usage:04X}",
                     "input_report_byte_length": usb.input_length, "output_report_byte_length": usb.output_length,
                     "feature_report_byte_length": usb.feature_length}}


def never():
    raise AssertionError("asked a device that isn't ours")


# -- the rules --------------------------------------------------------------------------------


@pytest.mark.parametrize("product", [0x7077, 0x7092, 0x7078, 0x7093, 0x0001])
def test_a_wheel_with_stock_is_never_asked_anything(product):
    with pytest.raises(NotOurs, match="stock"):
        recognise(replace(STOCK, product=product), never)
    for close in ({"product": product, "release": 0x0192}, {"product": product, "feature_length": 5}):   # even if the rest fits
        with pytest.raises(NotOurs, match="stock"):
            recognise(replace(OURS, **close), never)
    if product != 0x7077:
        with pytest.raises(NotOurs, match="stock"):
            recognise(replace(OURS, product=product), never)


def test_the_test_builds_before_0_1_4_had_another_number_and_are_still_known():
    assert looks_like_ours(Usb(*identity.TEST_ID, 0x0013, 1, 4, 57, 64, 113))


@pytest.mark.parametrize("change", [{"vendor": 0x1D50}, {"product": 2}, {"usage": 5}, {"usage_page": 12}, {"input_length": 56},
                                    {"output_length": 63}, {"feature_length": 32}])
def test_a_device_that_looks_different_is_never_asked_anything(change):
    assert looks_like_ours(OURS)
    with pytest.raises(NotOurs):
        recognise(replace(OURS, **change), never)


def test_what_the_wheel_says_must_fit():
    good = FIRMWARE.encode()
    assert recognise(OURS, lambda: good) == FIRMWARE and str(FIRMWARE) == "OpenVelocity 0.1.4 (test build)"
    assert decode(good[:-1] + b"\7") == FIRMWARE  # spare bytes are for later
    bad = [None, b"", good[:-1], good + b"\0", bytes(33), good[:1] + b"o" + good[2:], b"\x4f" + good[1:],
           good[:13] + b"\2" + good[14:], good[:18] + b"\2" + good[19:], replace(FIRMWARE, board=2).encode(),
           replace(FIRMWARE, version=(0, 2, 1)).encode()]
    for report in bad:
        with pytest.raises(NotOurs):
            recognise(OURS, lambda: report)
    for number, advice in ((fmt.VERSION - 1, "wheel's firmware"), (fmt.VERSION + 1, "the app")):
        with pytest.raises(NotOurs, match=f"Update {'the ' if number < fmt.VERSION else ''}{advice}"):
            recognise(OURS, lambda: replace(FIRMWARE, settings_format=number).encode())


# -- the app ----------------------------------------------------------------------------------


class Swapped(SimulatedWheel):
    """Any wheel, which notes what it was asked."""

    def __init__(self):
        super().__init__()
        self.now, self.says, self.asked = OURS, FIRMWARE.encode(), []

    def usb(self):
        return self.now

    def identity(self):
        self.asked.append("identity")
        return self.says

    def read(self):
        self.asked.append("read")
        return super().read()

    def write(self, data):
        self.asked.append("write")
        return super().write(data)


@pytest.mark.parametrize("usb, says, asked", [(STOCK, None, []), (OURS, None, ["identity"]),
                                              (OURS, replace(FIRMWARE, settings_format=9).encode(), ["identity"])])
def test_a_wheel_swapped_while_the_page_is_open_is_left_alone(usb, says, asked):
    link = Swapped()
    app = app_for(link)
    start = get(app)
    link.now, link.says, link.asked = usb, says, []
    status, body = post(app, fmt.to_dict(NEW), start)
    assert status == 503 and body["error"] and link.asked == asked
    assert app.handle("/api/settings")[0] == 503 and link.asked == asked * 2


def test_the_page_gets_the_version():
    body = json.loads(app_for(SimulatedWheel()).handle("/api/settings")[2])
    assert body["firmware"] == "OpenVelocity 0.1.4 (test build)" and body["simulated"] is True


# -- finding one on a computer, which only looks -----------------------------------------------


@pytest.fixture
def plugged(monkeypatch):
    def plug(*devices):
        class Hid:
            hid_device_paths = staticmethod(lambda v, p: [str(i) for i, d in enumerate(devices) if (d.vendor, d.product) == (v, p)])
            query_caps = staticmethod(lambda path: caps(devices[int(path)]))
            read_reports = staticmethod(lambda *a: never())
        monkeypatch.setattr(wheel, "_platform", lambda: Hid)
        monkeypatch.setattr(wheel_info.devices, "enumerate_velocityone", lambda mask: {"ok": True, "devices": []})
    return plug


def test_info_and_health_name_our_firmware(plugged):
    media_keys = replace(OURS, usage_page=12, usage=1, input_length=2, output_length=0, feature_length=0)
    plugged(media_keys, OURS)  # Windows shows the media keys as a device of their own
    found = wheel.find_wheel()
    assert (found.program, found.base_version, found.input_length) == ("OpenVelocity", "0.1.4", 57)
    info = wheel_info.collect()
    assert info["present"] and info["program"] == "OpenVelocity" and info["problem"] is None
    assert "looks like OpenVelocity 0.1.4" in wheel_info.render(info)
    assert [c["status"] for c in health.wheel_checks()] == [health.OK]


def test_other_devices_with_the_test_number_are_not_wheels(plugged):
    plugged(replace(OURS, vendor=identity.TEST_ID[0], product=identity.TEST_ID[1], input_length=9))
    with pytest.raises(wheel.WheelError, match="no VelocityOne"):
        wheel.find_wheel()
    plugged(STOCK, OURS)
    with pytest.raises(wheel.WheelError, match="found 2"):
        wheel.find_wheel()


def test_without_a_wheel_the_settings_say_so():
    app = companion.Companion(companion.Latest(), info_fn=dict, health_fn=lambda _a: {})
    status, _, body = app.handle("/api/settings")
    assert status == 503 and "No wheel" in json.loads(body)["error"]
    assert post(app, fmt.to_dict(NEW), fmt.to_dict(NEW))[0] == 503


# -- the compiled firmware ---------------------------------------------------------------------


def shown(device, report):
    """What a computer sees, worked out from the program's own descriptors."""
    d = hid_linux.parse_descriptor(report)
    return Usb(int.from_bytes(device[8:10], "little"), int.from_bytes(device[10:12], "little"), int.from_bytes(device[12:14], "little"),
               d["usage_page"], d["usage"], d["input_length"], d["output_length"], d["feature_length"])


def test_the_compiled_firmware_is_recognised(ready):  # noqa: F811
    seen = shown(ready.request(0x80, 6, 0x0100, 0, 18), ready.request(0x81, 6, 0x2200, 0, 4096))
    assert seen == SimulatedWheel().usb() == OURS
    report = ready.request(0xA1, 1, 0x0350, 0, 33)
    assert report[:23] == SimulatedWheel().identity()[:23] and report[23] == 1 and not any(report[30:])
    assert recognise(seen, lambda: report) == FIRMWARE
    assert ready.request(0xA1, 1, 0x0150, 0, 33) is None  # a feature report only
    assert ready.request(0x21, 9, 0x0350, 0, 33, report) is None  # and read-only
    assert ready.request(0xA1, 1, 0x0350, 0, 33) == report


def test_test_builds_say_so():
    """A number that isn't ours must never be on a release, so app and firmware both mark it."""
    assert FIRMWARE.test_build == ((OURS.vendor, OURS.product) in (identity.TEST_ID, identity.STOCK_LOOK))


def test_round_trip_on_the_virtual_wheel(image, tmp_path):  # noqa: F811
    """The app recognises, reads and changes our program over simulated USB, with every chip on one clock."""
    from build import build
    from openvelocity.vwheel.wheel import Wheel

    virtual = Wheel(build("panel", tmp_path).read_bytes(), image)
    assert virtual.ready()

    class Link:
        simulated = True

        def ask(self, *request, **more):
            answer = virtual.computer.request(*request, **more)
            assert virtual.until(lambda: answer)
            return answer[0]

        def usb(self):
            return shown(virtual.computer.descriptors["device"], virtual.computer.descriptors["report"])

        def identity(self):
            return self.ask(0xA1, 1, 0x0350, length=33)

        def read(self):
            return self.ask(0xA1, 1, 0x034F, length=113)[1:]

        def write(self, data):
            return self.ask(0x21, 9, 0x034F, bytes([fmt.REPORT_ID]) + data) is not None

    app = companion.Companion(companion.Latest(), info_fn=dict, health_fn=lambda _a: {}, settings=SettingsStore(Link()))
    start = get(app)
    assert start == fmt.to_dict(fmt.Settings())
    assert post(app, fmt.to_dict(NEW), start) == (200, {"settings": fmt.to_dict(NEW)}) and get(app) == fmt.to_dict(NEW)
    assert not virtual.computer.errors
