"""Read-only USB device enumeration via Windows PnP (PowerShell) or Linux sysfs.

This module never opens the device and never sends reports. It filters the
PNP device tree for the vendor ID observed in the handoff (10F5) and parses
instance IDs. Device serials are masked by default (security policy).
"""

from __future__ import annotations

import json
import re
import subprocess
import sys

VENDOR_ID = "10F5"
_POWERSHELL = "powershell.exe"

_PNP_QUERY = (
    "Get-PnpDevice -PresentOnly | "
    "Where-Object { $_.InstanceId -match 'VID_10F5' } | "
    "Select-Object Status,Class,FriendlyName,InstanceId | "
    "ConvertTo-Json -Compress"
)

_INSTANCE = re.compile(
    r"USB\\VID_(?P<vid>[0-9A-Fa-f]{4})&PID_(?P<pid>[0-9A-Fa-f]{4})(?:&MI_(?P<mi>\d+))?\\(?P<serial>[^\\@]+)",
    re.IGNORECASE,
)


def mask_serial(serial: str, keep: int = 4) -> str:
    """Mask the middle of a serial: keep a short prefix and suffix only."""
    if len(serial) <= keep + 3:
        return "***"
    return serial[:3] + "…" + serial[-keep:]


def parse_pnp_json(text: str) -> list[dict]:
    """Parse PowerShell ConvertTo-Json output into sanitized device records."""
    try:
        data = json.loads(text)
    except ValueError:
        return []
    if isinstance(data, dict):  # single result
        data = [data]
    out = []
    for d in data:
        instance = d.get("InstanceId", "")
        m = _INSTANCE.search(instance)
        rec = {
            "status": d.get("Status"),
            "class": d.get("Class"),
            "friendly_name": d.get("FriendlyName"),
            "instance_id": instance,
            "usb": None,
        }
        if m:
            serial = m.group("serial")
            rec["usb"] = {
                "vid": m.group("vid").upper(),
                "pid": m.group("pid").upper(),
                "interface": int(m.group("mi")) if m.group("mi") is not None else None,
                "serial_masked": mask_serial(serial),
            }
        out.append(rec)
    return out


def enumerate_velocityone(mask: bool = True) -> dict:
    """Live, read-only enumeration. Returns {ok, devices, error}. Linux never reads serials."""
    if sys.platform.startswith("linux"):
        from . import hid_linux

        try:
            return {"ok": True, "devices": hid_linux.enumerate_devices(int(VENDOR_ID, 16)), "error": None}
        except OSError as e:
            return {"ok": False, "devices": [], "error": f"{type(e).__name__}: {e}"}
    try:
        proc = subprocess.run(
            [_POWERSHELL, "-NoProfile", "-NonInteractive", "-Command", _PNP_QUERY],
            capture_output=True,
            text=True,
            timeout=60,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),   # or the app flashes up a black window
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"ok": False, "devices": [], "error": f"{type(e).__name__}: {e}"}
    if proc.returncode != 0:
        return {"ok": False, "devices": [], "error": (proc.stderr or "").strip()[:300]}
    devices = parse_pnp_json(proc.stdout)
    if not mask:
        return {"ok": True, "devices": devices, "error": None}
    masked = []
    for d in devices:
        if d["usb"] and "serial_masked" in d["usb"]:
            # instance_id still contains the raw serial; sanitize the copy we report
            d = dict(d)
            d["instance_id"] = _INSTANCE.sub(
                lambda m: m.group(0).replace(m.group("serial"), mask_serial(m.group("serial"))),
                d["instance_id"],
            )
        masked.append(d)
    return {"ok": True, "devices": masked, "error": None}


def velocityone_present(result: dict) -> bool:
    return any(
        d["usb"] and d["usb"]["vid"] == VENDOR_ID and d["usb"]["pid"] == "7077"
        for d in result.get("devices", [])
    )
