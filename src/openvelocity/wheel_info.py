"""Device and version information for the `info` command. Listens only; requests nothing."""

from __future__ import annotations

from dataclasses import asdict

from . import devices, wheel

INFERRED = ("base_heartbeat", "pedals", "shifter")


def collect(wait_s: float = 4.0) -> dict:
    """What is connected and which versions it reports. Raises WheelError if PnP fails."""
    result = devices.enumerate_velocityone(mask=True)
    if not result["ok"]:
        raise wheel.WheelError(f"enumeration failed: {result['error']}")
    interfaces = [d for d in result["devices"] if devices.velocityone_present({"devices": [d]})]
    info = {
        "known_device": {"vid": "10F5", "pid": "7077", "name": "VelocityOne Race"},
        "present": bool(interfaces),
        "program": "stock" if interfaces else None,
        "interfaces": interfaces,
        "versions": {"base": None, "base_heartbeat": None, "display": None, "pedals": None, "shifter": None},
        "inferred_versions": list(INFERRED),
        "state": None,
        "problem": None,
        "unknowns": ["installed rim version", "bootloader/update behavior"],
        "note": "read-only: listens for input reports and sends none",
    }
    try:
        found = wheel.find_wheel()
        info["versions"]["base"] = found.base_version
        info["program"] = found.program
        if found.program != "stock":  # it sends none of stock's status reports
            info["present"] = True
            return info
        state = wheel.read_state(found, wait_s)
    except wheel.WheelError as exc:
        info["problem"] = str(exc)
        return info
    if state is None:
        info["problem"] = f"no status report within {wait_s:g} s"
        return info
    info["versions"].update(
        base_heartbeat=state.base_version, display=state.display_version,
        pedals=state.pedals_version, shifter=state.shifter_version,
    )
    info["state"] = {k: v for k, v in asdict(state).items() if not k.endswith("_version")}
    return info


def render(info: dict) -> str:
    if info["program"] not in (None, "stock"):
        return (f"VelocityOne Race: connected, looks like {info['program']} {info['versions']['base']}\n"
                "  Its settings can't be changed from here yet: that isn't allowed on a real wheel.")
    lines = [f"VelocityOne Race (10F5:7077): {'connected' if info['present'] else 'not found'}"]
    if info["present"]:
        for name in ("base", "display", "pedals", "shifter"):
            value = info["versions"][name] or "not reported"
            mark = "  (inferred)" if info["versions"][name] and name in INFERRED else ""
            lines.append(f"  {name + ':':<9} {value}{mark}")
        if info["state"]:
            lines.append(f"  profile slot field: {info['state']['active_slot']}")
    if info["problem"]:
        lines.append(f"  problem: {info['problem']}")
    return "\n".join(lines)
