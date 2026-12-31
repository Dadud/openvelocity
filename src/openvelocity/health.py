"""Health checks for the `doctor` command. Read-only: nothing is sent to the wheel."""

from __future__ import annotations

import importlib.util
import sys

from . import config, inventory, wheel

OK, WARN, FAIL, SKIP = "ok", "warn", "fail", "skip"


def _check(name: str, status: str, detail: str) -> dict:
    return {"name": name, "status": status, "detail": detail}


def wheel_checks(wait_s: float = 4.0) -> list[dict]:
    """USB mode, input access and heartbeat. Later checks are skipped once one can't pass."""
    checks = []
    try:
        modes = wheel.usb_modes()
        if modes and "normal" not in modes:
            return [_check("wheel", FAIL, f"connected in {', '.join(modes)} mode; only normal PC/Xbox mode is read")]
        found = wheel.find_wheel()
        if found.program != "stock":  # it sends none of stock's status reports
            return [_check("wheel", OK, f"connected, looks like {found.program} {found.base_version}")]
        checks.append(_check("wheel", OK, f"connected, base {found.base_version}"))
    except wheel.WheelError as exc:
        return [_check("wheel", FAIL, str(exc))]
    try:
        state = wheel.read_state(found, wait_s)
    except wheel.WheelError as exc:
        return [*checks, _check("input", FAIL, str(exc))]
    if state is None:
        return [*checks, _check("input", WARN, f"no status report within {wait_s:g} s")]
    checks.append(_check("input", OK, "status report received"))
    if state.base_version == found.base_version:
        checks.append(_check("versions", OK, "USB and status report agree on the base version"))
    else:
        checks.append(_check("versions", WARN, f"base is {found.base_version} over USB but "
                                               f"{state.base_version} in the status report"))
    return checks


def archive_check(flag: str | None) -> dict:
    """The firmware archive is optional: a missing one only fails if it was configured."""
    path = config.resolve_archive(flag)
    problem = config.archive_error(path)
    if problem:
        if path == config.DEFAULT_ARCHIVE:
            return _check("archive", SKIP, "none configured (optional)")
        return _check("archive", FAIL, problem)
    report = inventory.verify_archive(path)
    counts = f"{len(report['verified'])} verified, {len(report['mismatch'])} mismatched, {len(report['missing'])} missing"
    return _check("archive", OK if report["ok"] else FAIL, counts)


def run(archive: str | None = None, wait_s: float = 4.0) -> dict:
    checks = [_check("python", OK, sys.version.split()[0])]
    missing = [m for m in ("dnfile", "dncil", "PIL") if importlib.util.find_spec(m) is None]
    checks.append(_check("extras", OK, "all installed" if not missing else
                         f"not installed (optional): {', '.join(missing)}"))
    checks.append(archive_check(archive))
    checks += wheel_checks(wait_s)
    return {"ok": all(c["status"] != FAIL for c in checks), "checks": checks,
            "safety": "read-only build; no hardware write paths exist"}


def render(report: dict) -> str:
    lines = [f"[{c['status']:<4}] {c['name']}: {c['detail']}" for c in report["checks"]]
    return "\n".join([*lines, "", "healthy" if report["ok"] else "problems found"])
