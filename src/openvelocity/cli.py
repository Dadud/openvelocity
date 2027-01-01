"""OpenVelocity CLI — read-only commands.

There is deliberately NO command that writes to hardware. Subcommands:
  devices          enumerate VelocityOne USB devices (read-only, sanitized)
  info             connected wheel and the versions it reports
  doctor           environment / archive / device health report
  monitor          live steering, pedals and buttons (listens only)
  manifest verify  re-hash archive payloads against MANIFEST.txt
  manifest json    machine-readable component inventory
  inspect FILES    firmware-image inspection (entropy/strings/decoders)
  compare A B      byte-level image comparison
  capture decode   parse/decode a capture container (JSONL)
  capture convert  turn a USBPcap or usbmon file into that container
  dash preview DIR draw a dash skin page to an image (offline)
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
    from . import wheel, wheel_info

    try:
        info = wheel_info.collect()
    except wheel.WheelError as exc:
        return _fail(str(exc))
    _emit(info, args.json, wheel_info.render(info))
    return 0


def cmd_doctor(args) -> int:
    from . import health

    report = health.run(args.archive)
    _emit(report, args.json, health.render(report))
    return 0 if report["ok"] else 1


def connect(home, firmware=None, dash=None, simulate=False, **how):
    """The app behind its pages, and the thread that listens to the wheel. Same for the browser and for the window."""
    from . import companion, health, updates, wheel_info
    from .games import BeamNG
    from .open_wheel import SettingsStore, SimulatedWheel
    from pathlib import Path

    latest = companion.Latest()
    store = SettingsStore(SimulatedWheel()) if simulate else None
    changes = None
    if not simulate and sys.platform == "win32":
        from .real_link import PedalsLink, RealLink, WheelSettings, WindowsBus, look_at_rim

        bus = WindowsBus(awake=False)
        store = SettingsStore(WheelSettings(bus))
        file = Path(firmware) if firmware else max((home / "firmware").glob("*.ovfw"), default=None)
        changes = updates.Updates(file, home / "notes", RealLink(bus, patience=0).look, updates.usual_places(home),
                                  look_pedals=PedalsLink(WindowsBus(awake=False, part="pedals"), patience=0).look,
                                  look_rim=lambda rim=WindowsBus(awake=False, part="rim"): look_at_rim(rim), **how)
    app = companion.Companion(latest, info_fn=wheel_info.collect, health_fn=health.run,
                              dash_png=Path(dash) if dash else None, settings=store, updates=changes,
                              beamng=None if simulate or sys.platform != "win32" else BeamNG())
    return app, companion.Follower(latest, lambda: bool(changes and changes.busy))


def cmd_companion(args) -> int:
    from . import companion
    from pathlib import Path
    import threading
    import webbrowser

    url = f"http://127.0.0.1:{args.port}/"
    app, follower = connect(Path(args.home), args.firmware, args.dash, args.simulate)
    try:
        server = companion.make_server(app, "127.0.0.1", args.port)
    except OSError:
        if args.open:  # it already runs
            webbrowser.open(url)
            return 0
        return _fail(f"port {args.port} is in use. Is the companion already running?")
    follower.start()
    print(f"companion on {url} (Ctrl+C stops)", file=sys.stderr)
    if args.open:
        threading.Timer(0.3, webbrowser.open, (url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        follower.stop()
    return 0


def cmd_monitor(args) -> int:
    from . import monitor, wheel

    live = sys.stdout.isatty() and not args.json
    try:
        found = wheel.find_wheel()
        if not args.json:
            print("listening; move a control. Ctrl+C stops.", file=sys.stderr)
        reports = wheel.read_reports(found, timeout_ms=100)
        try:
            count = monitor.run(reports, sys.stdout, seconds=args.seconds, as_json=args.json, raw=args.raw, live=live)
        finally:
            getattr(reports, "close", lambda: None)()
    except wheel.WheelError as exc:
        return _fail(str(exc))
    return 0 if count else _fail("no control reports arrived; the wheel sends them only when a control moves", 1)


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
    if args.capture_cmd == "convert":
        from . import usb_capture

        if not args.out:
            return _fail("capture convert needs --out FILE")
        if Path(args.out).exists():
            return _fail(f"output already exists: {args.out}")
        device = [] if args.device is None else ["--device", str(args.device)]
        return usb_capture.main([args.file, args.out, *device])
    if args.out or args.device is not None:
        return _fail("--out and --device are only for capture convert")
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


def cmd_dash(args) -> int:
    from . import skin_preview

    out = Path(args.out)
    if out.exists():
        return _fail(f"output already exists: {out}")
    try:
        package = skin_preview.load(args.package)
        image, notes = skin_preview.render(package, args.page)
        image.save(out)
    except (OSError, ValueError) as exc:
        return _fail(str(exc))
    result = {"out": str(out), "page": args.page, "pages": len(package.pages), "notes": notes}
    _emit(result, args.json, "\n".join([f"wrote {out} (page {args.page} of 0 to {len(package.pages) - 1})", *notes]))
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


def _positive_seconds(text: str) -> float:
    value = float(text)
    if not 0 < value < float("inf"):
        raise argparse.ArgumentTypeError("must be a positive number")
    return value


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

    s = sub.add_parser("info", help="connected wheel and the versions it reports")
    s.set_defaults(fn=cmd_info)

    s = sub.add_parser("doctor", help="environment / archive / device health")
    s.set_defaults(fn=cmd_doctor)

    s = sub.add_parser("monitor", help="live steering, pedals and buttons (listens only)")
    s.add_argument("--seconds", type=_positive_seconds, help="stop after this long; default: until Ctrl+C")
    s.add_argument("--raw", action="store_true", help="show raw field values instead of percentages")
    s.set_defaults(fn=cmd_monitor)

    s = sub.add_parser("companion", help="local web app: live controls, settings and firmware updates")
    s.add_argument("--port", type=int, default=8765, help="local port; default 8765")
    s.add_argument("--dash", metavar="PNG", help="dash preview image to serve at /dash.png")
    s.add_argument("--open", action="store_true", help="open it in your browser")
    s.add_argument("--firmware", metavar="OVFW", help="the firmware file; default: the newest in HOME/firmware")
    s.add_argument("--home", default=".", help="folder with firmware, stock and notes; default: this one")
    s.add_argument("--simulate", action="store_true",
                   help="try the open-firmware settings page on a simulated wheel")
    s.set_defaults(fn=cmd_companion)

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
    s.add_argument("capture_cmd", choices=["decode", "replay", "convert"])
    s.add_argument("file")
    s.add_argument("--out", help="new JSONL file for convert (keep it under captures/)")
    s.add_argument("--device", type=int, help="USB device address for convert, if the wheel isn't found by itself")
    s.set_defaults(fn=cmd_capture)

    s = sub.add_parser("dash", help="dash skin packages (offline)")
    s.add_argument("dash_cmd", choices=["preview"])
    s.add_argument("package", help="folder with 14*.bin, 22*.bin and *.icl files")
    s.add_argument("--page", type=int, default=0, help="page number, from 0")
    s.add_argument("--out", required=True, help="new image file, such as page.png")
    s.set_defaults(fn=cmd_dash)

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
