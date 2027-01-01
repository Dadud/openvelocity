"""Tripwire for the read-only posture (docs/safety.md, decision 0003).

No module or tool may name a host-to-device write API. This is a tripwire, not a proof:
it catches the common Windows HID, hidapi and libusb write calls by name. A future
allowlisted writer goes in WRITE_PATH_ALLOWLIST only after its safety review is merged.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

WRITE_APIS = [
    # Windows HID and file I/O
    "HidD_SetFeature", "HidD_SetOutputReport", "HidD_SetConfiguration",
    "IOCTL_HID_SET_FEATURE", "IOCTL_HID_SET_OUTPUT_REPORT", "IOCTL_HID_WRITE_REPORT",
    "WriteFile", "WriteFileEx", "GENERIC_WRITE",
    # hidapi
    "hid_write", "hid_send_feature_report", "hid_send_output_report",
    # libusb / pyusb / hidraw helpers
    "libusb_control_transfer", "libusb_interrupt_transfer", "libusb_bulk_transfer",
    "ctrl_transfer", "HIDIOCSFEATURE", "HIDIOCSOUTPUT",
]
WRITE_PATH_ALLOWLIST = {"src/openvelocity/real_link.py"}  # decisions 0012 and 0016


def test_no_device_write_apis_outside_the_allowlist():
    pattern = re.compile(r"\b(" + "|".join(map(re.escape, WRITE_APIS)) + r")\b")
    hits = []
    for folder in ("src", "tools"):
        for path in sorted((ROOT / folder).rglob("*.py")):
            rel = path.relative_to(ROOT).as_posix()
            if rel in WRITE_PATH_ALLOWLIST:
                continue
            for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                m = pattern.search(line)
                if m:
                    hits.append(f"{rel}:{lineno}: {m.group(1)}")
    assert not hits, (
        "device write APIs found; OpenVelocity is read-only (docs/safety.md). "
        "See docs/decisions/0003-allowlisted-write-path.md: " + "; ".join(hits)
    )


def test_only_one_file_may_write():
    """A second one needs a decision of its own, and then a change here that the owner sees."""
    assert WRITE_PATH_ALLOWLIST == {"src/openvelocity/real_link.py"}
    users = [p.relative_to(ROOT).as_posix() for folder in ("src", "tools") for p in (ROOT / folder).rglob("*.py")
             if "real_link" in p.read_text(encoding="utf-8")]
    assert sorted(users) == ["src/openvelocity/cli.py", "src/openvelocity/desktop.py", "src/openvelocity/installer.py", "src/openvelocity/open_wheel.py",
                              "src/openvelocity/real_link.py",
                             "src/openvelocity/update_window.py", "src/openvelocity/updates.py",
                             "src/openvelocity/vwheel/install.py", "src/openvelocity/vwheel/pedals_install.py"]


def test_tripwire_matches_write_calls():
    pattern = re.compile(r"\b(" + "|".join(map(re.escape, WRITE_APIS)) + r")\b")
    assert pattern.search("ok = hid.hid_send_feature_report(dev, buf, n)")
    assert pattern.search("kernel32.WriteFile(handle, buf, n, None, None)")
    assert not pattern.search("HID_SET_REPORT = 0x09  # a decoder constant")
