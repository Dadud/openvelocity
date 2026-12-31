import json

from openvelocity import devices
from openvelocity.devices import mask_serial, parse_pnp_json, velocityone_present


def test_mask_serial():
    assert mask_serial("123456789012") == "123…9012"
    assert mask_serial("ab") == "***"
    assert mask_serial("") == "***"


def test_parse_pnp_json_list():
    ps_output = json.dumps(
        [
            {
                "Status": "OK",
                "Class": "HIDClass",
                "FriendlyName": "USB Input Device",
                "InstanceId": "USB\\VID_10F5&PID_7077&MI_00\\7&A1B2C3D4&0&0000",
            },
            {
                "Status": "OK",
                "Class": "USB",
                "FriendlyName": "USB Composite Device",
                "InstanceId": "USB\\VID_10F5&PID_7077\\123456789012@A",
            },
            {
                "Status": "OK",
                "Class": "MEDIA",
                "FriendlyName": "VelocityOne Race",
                "InstanceId": "USB\\VID_10F5&PID_7077&MI_01\\7&A1B2C3D4&0&0001",
            },
        ]
    )
    devices = parse_pnp_json(ps_output)
    assert len(devices) == 3
    root = devices[1]
    assert root["usb"]["vid"] == "10F5"
    assert root["usb"]["pid"] == "7077"
    assert root["usb"]["interface"] is None
    assert "123456789012" not in root["usb"]["serial_masked"]
    child = devices[0]
    assert child["usb"]["interface"] == 0
    assert velocityone_present({"devices": devices}) is True


def test_parse_pnp_json_single_object_and_garbage():
    one = json.dumps({"Status": "OK", "Class": "USB", "FriendlyName": "X", "InstanceId": "USB\\VID_045E&PID_0040\\ABC"})
    devices = parse_pnp_json(one)
    assert len(devices) == 1
    assert devices[0]["usb"]["vid"] == "045E"
    assert velocityone_present({"devices": devices}) is False
    assert parse_pnp_json("<not json>") == []


def test_non_usb_paths_have_no_usb_record():
    ps_output = json.dumps(
        [{"Status": "OK", "Class": "HIDClass", "FriendlyName": "HID-compliant game controller",
          "InstanceId": "HID\\VID_10F5&PID_7077&MI_00\\8&D4C3B2A1&0&0000"}]
    )
    devices = parse_pnp_json(ps_output)
    assert devices[0]["usb"] is None


def test_the_list_we_show_has_no_serial_anywhere(monkeypatch):
    raw = json.dumps([{"Status": "OK", "Class": "USB", "FriendlyName": "Race",
                       "InstanceId": "USB\\VID_10F5&PID_7077\\123456789012"}])
    monkeypatch.setattr(devices.sys, "platform", "win32")
    monkeypatch.setattr(devices.subprocess, "run", lambda *a, **k: devices.subprocess.CompletedProcess(a, 0, raw, ""))
    assert "123456789012" not in str(devices.enumerate_velocityone())
    assert "123456789012" in str(devices.enumerate_velocityone(mask=False))  # only when asked for
