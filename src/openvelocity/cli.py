"""OpenVelocity CLI — read-only commands.

There is deliberately NO command that writes to hardware. Subcommands:
  devices          enumerate VelocityOne USB devices (read-only, sanitized)
  info             detail the known composite device + expected components
  doctor           environment / archive / device health report
  manifest verify  re-hash archive payloads against MANIFEST.txt
  manifest json    machine-readable component inventory
  inspect FILES    firmware-image inspection (entropy/strings/decoders)
  compare A B      byte-level image comparison
  capture decode   parse/decode a capture container (JSONL)
  netmeta DLL      .NET assembly facts (P/Invoke, name matches, string xrefs)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import capture, config, devices, image_inspector, inventory


def _emit(data, as_json: bool, text: str | None = None) -> None:
    if as_json:
        print(json.dumps(data, indent=2, default=str))
    elif text is not None:
        print(text)
    else:
        print(json.dumps(data, indent=2, default=str))


def _fail(msg: str, code: int = 2) -> int:
    print(f"error: {msg}", file=sys.stderr)
    return code


def cmd_devices(args) -> int:
    result = devices.enumerate_velocityone(mask=not args.no_mask)
    if not result["ok"]:
        return _fail(f"enumeration failed: {result['error']}")
    _emit(result["devices"], args.json)
    return 0


def cmd_info(args) -> int:
    result = devices.enumerate_velocityone(mask=True)
    if not result["ok"]:
        return _fail(f"enumeration failed: {result['error']}")
    wheel = [d for d in result["devices"] if devices.velocityone_present({"devices": [d]})]
    info = {
        "known_device": {"vid": "10F5", "pid": "7077", "name": "VelocityOne Race"},
        "present": bool(wheel),
        "interfaces": wheel,
        "expected_components": {
            "MI_00": "HID game controller (input; flash channel hypothesized, unverified)",
            "MI_01": "USB Audio (headset pass-through)",
        },
        "unknowns": [
            "vendor HID report protocol",
            "bootloader/update re-enumeration identity",
            "firmware versions installed on device (not queried: no vendor query protocol verified)",
        ],
        "note": "read-only enumeration; this tool issues no HID reports",
    }
    _emit(info, args.json)
    return 0


def cmd_doctor(args) -> int:
    checks: dict = {}
    checks["python"] = sys.version.split()[0]
    try:
        import pytest  # noqa: F401

        checks["pytest"] = "available"
    except ImportError:
        checks["pytest"] = "missing"
    try:
        import dnfile  # noqa: F401

        checks["dnfile"] = "available"
    except ImportError:
        checks["dnfile"] = "missing (optional; needed for netmeta)"
    archive = config.resolve_archive(args.archive)
    problem = config.archive_error(archive)
    checks["archive"] = {"path": archive, "usable": problem is None, "problem": problem}
    if problem is None:
        report = inventory.verify_archive(archive)
        checks["archive"]["verify_ok"] = report["ok"]
        checks["archive"]["verified_count"] = len(report["verified"])
        checks["archive"]["mismatch_count"] = len(report["mismatch"])
        checks["archive"]["missing_count"] = len(report["missing"])
    enum = devices.enumerate_velocityone()
    checks["enumeration"] = {"ok": enum["ok"], "wheel_present": devices.velocityone_present(enum)}
    checks["safety"] = "read-only build; no hardware write paths exist"
    ok = (
        checks["archive"]["usable"]
        and checks["archive"].get("verify_ok", False)
        and checks["enumeration"]["ok"]
    )
    _emit({"ok": ok, "checks": checks}, args.json)
    return 0 if ok else 1


def cmd_manifest(args) -> int:
    archive = config.resolve_archive(args.archive)
    problem = config.archive_error(archive)
    if problem:
        return _fail(problem)
    if args.manifest_cmd == "verify":
        report = inventory.verify_archive(archive)
        if args.json:
            _emit(report, True)
        else:
            print(
                f"archive: {archive}\n"
                f"verified: {len(report['verified'])}  mismatch: {len(report['mismatch'])}  "
                f"missing: {len(report['missing'])}  parse_errors: {len(report['parse_errors'])}"
            )
            for m in report["mismatch"]:
                print(f"  MISMATCH {m['name']}: {', '.join(m['fields'])}")
            for m in report["missing"]:
                print(f"  MISSING  {m}")
        return 0 if report["ok"] else 1
    _emit(inventory.build_inventory(archive), args.json or True)
    return 0


def cmd_inspect(args) -> int:
    reports = [image_inspector.inspect_file(f) for f in args.files]
    _emit(reports if len(reports) > 1 else reports[0], args.json or True)
    return 0


def cmd_compare(args) -> int:
    a = Path(args.a).read_bytes()
    b = Path(args.b).read_bytes()
    _emit(image_inspector.compare_images(a, b), args.json or True)
    return 0


def cmd_capture(args) -> int:
    try:
        with Path(args.file).open(encoding="utf-8") as handle:
            limit = 4 * 1024 * 1024
            text = handle.read(limit + 1) if args.capture_cmd == "replay" else handle.read()
    except (OSError, UnicodeError) as exc:
        return _fail(f"cannot read capture: {exc}")
    if args.capture_cmd == "replay" and len(text) > limit:
        return _fail("replay capture exceeds 4 Mi characters")
    frames, errors = capture.parse_jsonl(text)
    if args.capture_cmd == "replay":
        from .replay import replay_input

        if errors:
            lines = ", ".join(f"line {error.line}" for error in errors[:20])
            return _fail(f"malformed replay capture ({len(errors)} errors): {lines}")
        events, problems = replay_input(frames)
        if problems:
            return _fail(f"replay rejected ({len(problems)} errors): " + "; ".join(problems[:20]))
        _emit({"mode": "offline", "profile": "velocityone-race-windows-input", "events": events}, True)
        return 0
    if errors and not args.json:
        for e in errors[:20]:
            print(f"parse error line {e.line}: {e.problem}", file=sys.stderr)
    payload = {"summary": capture.summarize(frames), "parse_errors": len(errors)}
    if args.json:
        payload["frames"] = [
            {
                "index": f.index,
                "dir": f.direction,
                "len": len(f.data),
                "data_hex": f.data.hex(),
                "report_id_guess": f.report_id_guess(),
                "note": f.note,
            }
            for f in frames
        ]
        payload["error_lines"] = [{"line": e.line, "problem": e.problem} for e in errors]
        _emit(payload, True)
    else:
        print(f"frames: {len(frames)}  parse errors: {len(errors)}")
        for line in capture.decode_lines(frames):
            print(line)
    return 0


def cmd_netmeta(args) -> int:
    from . import netmeta
    path = Path(args.dll)
    if not path.is_file():
        return _fail(f"not a file: {path}")
    try:
        if args.calls is not None:
            report = netmeta.method_calls(path, args.calls)
        else:
            report = netmeta.method_string_xrefs(path) if args.xref else netmeta.inspect_assembly(path)
    except ModuleNotFoundError as exc:
        if exc.name not in {"dnfile", "dncil"}:
            raise
        return _fail("netmeta requires the optional .NET tools: pip install -e .[dotnet]")
    _emit(report, True)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="openvelocity",
        description="Independent read-first toolkit for the VelocityOne Race (Phase 0).",
    )
    p.add_argument("--archive", help="path to the private firmware archive")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("devices", help="enumerate VelocityOne USB devices")
    s.add_argument("--no-mask", action="store_true", help="do not mask serials (owner machine only)")
    s.set_defaults(fn=cmd_devices)

    s = sub.add_parser("info", help="known-device detail and expected component layout")
    s.set_defaults(fn=cmd_info)

    s = sub.add_parser("doctor", help="environment / archive / device health")
    s.set_defaults(fn=cmd_doctor)

    s = sub.add_parser("manifest", help="archive manifest operations")
    s.add_argument("manifest_cmd", choices=["verify", "json"])
    s.set_defaults(fn=cmd_manifest)

    s = sub.add_parser("inspect", help="inspect firmware image files")
    s.add_argument("files", nargs="+")
    s.set_defaults(fn=cmd_inspect)

    s = sub.add_parser("compare", help="byte-compare two images")
    s.add_argument("a")
    s.add_argument("b")
    s.set_defaults(fn=cmd_compare)

    s = sub.add_parser("capture", help="capture container operations")
    s.add_argument("capture_cmd", choices=["decode", "replay"])
    s.add_argument("file")
    s.set_defaults(fn=cmd_capture)

    s = sub.add_parser("netmeta", help=".NET assembly facts")
    s.add_argument("dll")
    mode = s.add_mutually_exclusive_group()
    mode.add_argument("--xref", action="store_true", help="update-method -> string-literal xref scan")
    mode.add_argument("--calls", metavar="METHOD_REGEX", help="static call sites of matching qualified methods")
    s.set_defaults(fn=cmd_netmeta)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.fn(args)
