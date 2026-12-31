"""The Windows device reader, on a real Windows without a wheel. Queries only; nothing is sent."""
import sys

import pytest

if sys.platform != "win32":
    pytest.skip("needs Windows", allow_module_level=True)

from openvelocity import hid_windows, wheel  # noqa: E402


def test_lists_devices_through_windows_itself():
    assert hid_windows.hid_device_paths(0xFFFF, 0xFFFF) == []
    assert wheel.usb_modes() == []
    with pytest.raises(wheel.WheelError, match="no VelocityOne"):
        wheel.find_wheel()


def test_a_device_that_went_away_is_an_error_and_not_a_crash():
    gone = r"\\?\hid#vid_10f5&pid_7077&mi_00#none"
    assert "CreateFileW" in hid_windows.query_caps(gone)["error"]
    with pytest.raises(OSError):
        next(hid_windows.read_reports(gone, 57, 10))


def test_structures_have_the_sizes_windows_documents():
    from ctypes import sizeof

    assert sizeof(hid_windows.HIDP_CAPS) == 64 and sizeof(hid_windows.GUID) == 16


def test_shown_paths_hide_the_serial():
    for start in ("\\\\?\\usb#vid_10f5&pid_7077#", "\\\\?\\hid#vid_10f5&pid_7077&mi_00&col01#", "USB\\VID_10F5&PID_7077\\"):
        assert hid_windows.mask_path(start + "7&SECRET12&0&0000#{4d1e55b2}") == start + "***#{4d1e55b2}"
