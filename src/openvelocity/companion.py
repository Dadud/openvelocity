"""Local web companion: versions, live controls, health, dash preview and open-firmware settings.

Stdlib server on 127.0.0.1. Live controls are HID reads via the same code path as the `monitor` command. Settings go
through `open_wheel.SettingsStore`, to a simulated wheel or one that runs our firmware. Updates open a window of their own
(`updates.py`). There is no device write anywhere in this module (tests/test_no_write_paths.py guards that).
"""
from __future__ import annotations

import json
import sys
import threading
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import identity, monitor, wheel
from . import race_reports
from . import settings as fmt
from .companion_page import FIRMWARE_HTML, HOME_HTML, SETTINGS_HTML
from .games import BeamNG, GameProblem
from .open_wheel import SettingsChanged, SettingsNotSaved, SettingsStore
from .updates import UpdateProblem, Updates

MAX_BODY = 16384


class Latest:
    """Thread-safe snapshot of the newest decoded controls and setting changes."""

    def __init__(self, change_limit: int = 20):
        self._lock = threading.Lock()
        self.controls: dict | None = None
        self.media: list[str] = []  # media keys held, from our firmware only
        self.changes: deque[str] = deque(maxlen=change_limit)
        self.error: str | None = None

    def record(self, rec: dict) -> None:
        with self._lock:
            if "text" in rec:
                self.changes.appendleft(rec["text"])
            else:
                self.controls = rec

    def record_media(self, keys: Iterable[str]) -> None:
        with self._lock:
            self.media = list(keys)

    def set_error(self, message: str | None) -> None:
        with self._lock:
            self.error = message

    def forget(self) -> None:
        """Another wheel, or the same one again."""
        with self._lock:
            self.controls, self.media, self.error = None, [], None

    def snapshot(self) -> dict:
        with self._lock:
            return {"controls": self.controls, "media": list(self.media),
                    "changes": list(self.changes), "error": self.error}


class ReaderThread(threading.Thread):
    """Feeds `latest` from a (elapsed, report) iterator. Daemon by default.

    `ours` names the spare buttons of our firmware. Its media keys are shown from any reader,
    since on Windows they come from a device path of their own. A reader of that path is
    `extra`: if it fails, the controls go on showing and the failure is listed as a change."""

    def __init__(self, reports: Iterable[tuple[float, bytes | None]], latest: Latest, ours: bool = False,
                 extra: bool = False):
        super().__init__(daemon=True)
        self._reports = reports
        self._latest = latest
        self._ours = ours
        self._extra = extra
        self._stopping = False  # Thread has a _stop of its own

    def stop(self) -> None:
        self._stopping = True

    def run(self) -> None:
        try:
            self._read()
        except wheel.WheelError as exc:  # unplugged, for example
            if self._extra:
                self._latest.record({"text": f"media keys can't be shown: {exc}"})
                self._latest.record_media(())
            else:
                self._latest.set_error(str(exc))

    def _read(self) -> None:
        for elapsed, report in self._reports:
            if self._stopping:
                return
            controls = race_reports.decode_controls(report) if report else None
            if controls is not None and (rec := monitor.as_record(elapsed, controls)):
                if self._ours:
                    rec["buttons"] = race_reports.open_button_names(controls)
                self._latest.record(rec)
                continue
            media = race_reports.decode_media(report) if report else None
            if media is not None:
                self._latest.record_media(media)
                continue
            if report:
                state = race_reports.decode_state(report)
                if state:
                    self._latest.record({"t": elapsed, "text":
                                         f"state: base {state.base_version}, display "
                                         f"{state.display_version}, slot {state.active_slot}"})
                    continue
                change = monitor_change(report)
                if change:
                    self._latest.record(change)


class Follower(threading.Thread):
    """Listens to the wheel for as long as the app runs, also when it is plugged in later, restarts or changes firmware."""

    def __init__(self, latest: Latest, paused: Callable[[], bool] = lambda: False, every: float = 1.0):
        super().__init__(daemon=True)
        self._latest, self._paused, self._every = latest, paused, every
        self._end = threading.Event()

    def stop(self) -> None:
        self._end.set()

    def run(self) -> None:
        while not self._end.is_set():
            if self._paused():
                self._latest.set_error("the firmware is being updated")
            else:
                try:
                    self._listen()
                except (wheel.WheelError, OSError) as exc:
                    self._latest.set_error(str(exc))
            self._end.wait(self._every)

    def _listen(self) -> None:
        found = wheel.find_wheel()
        self._latest.forget()
        ours, media = found.program != "stock", None
        if path := wheel.media_path(found):
            media = ReaderThread(wheel.read_path(path, race_reports.MEDIA_LENGTH, timeout_ms=100), self._latest, ours, extra=True)
            media.start()
        try:
            ReaderThread(self._until_end(wheel.read_reports(found, timeout_ms=100)), self._latest, ours).run()
        finally:
            if media:
                media.stop()

    def _until_end(self, reports: Iterable[tuple[float, bytes | None]]) -> Iterator[tuple[float, bytes | None]]:
        with closing(reports):  # type: ignore[type-var]
            for one in reports:
                if self._end.is_set() or self._paused():
                    return
                yield one


def monitor_change(report: bytes) -> dict | None:
    """Setting/profile changes the wheel announced by itself (EV-087/EV-089)."""
    from .monitor import _Settings

    if not hasattr(monitor_change, "_settings"):
        monitor_change._settings = _Settings()  # type: ignore[attr-defined]
    change = monitor_change._settings.feed(report)  # type: ignore[attr-defined]
    if change is None:
        return None
    return {"t": 0.0, "text": change.text, **change.record}


def _versions_payload(info_fn) -> tuple[int, bytes]:
    try:
        return 200, json.dumps(info_fn()).encode()
    except wheel.WheelError as exc:
        return 503, json.dumps({"error": str(exc)}).encode()


class Companion:
    """Pure request handlers, independent of the HTTP plumbing."""

    def __init__(self, latest: Latest, info_fn, health_fn,
                 dash_png: Path | None = None, settings: SettingsStore | None = None,
                 updates: Updates | None = None, beamng: BeamNG | None = None):
        self.beamng = beamng
        self.latest = latest
        self.info_fn = info_fn
        self.health_fn = health_fn
        self.dash_png = dash_png
        self.settings = settings
        self.updates = updates

    def handle(self, path: str) -> tuple[int, str, bytes]:
        if path in ("/", "/index.html"):
            return 200, "text/html; charset=utf-8", HOME_HTML.encode()
        if path == "/settings":
            return 200, "text/html; charset=utf-8", SETTINGS_HTML.encode()
        if path == "/firmware":
            return 200, "text/html; charset=utf-8", FIRMWARE_HTML.encode()
        if path == "/api/firmware":
            if self.updates is None:
                return _reply(503, error="Updates need the app on Windows, with a real wheel.")
            return _reply(200, **self.updates.state())
        if path == "/api/settings":
            return self._settings()
        if path == "/api/beamng":
            return _reply(200, **(self.beamng.state() if self.beamng else {"found": False, "ready": False}))
        if path == "/api/state":
            return 200, "application/json", json.dumps(self.latest.snapshot()).encode()
        if path == "/api/info":
            status, body = _versions_payload(self.info_fn)
            return status, "application/json", body
        if path == "/api/health":
            try:
                return 200, "application/json", json.dumps(self.health_fn(None)).encode()
            except Exception as exc:  # health inspects the archive; stay serving
                return 503, "application/json", json.dumps({"error": str(exc)}).encode()
        if path == "/dash.png":
            if self.dash_png is not None and Path(self.dash_png).exists():
                return 200, "image/png", Path(self.dash_png).read_bytes()
            return 404, "application/json", b'{"error": "no dash preview built"}'
        return 404, "application/json", b'{"error": "not found"}'

    def _settings(self) -> tuple[int, str, bytes]:
        if self.settings is None:
            return _reply(503, error="No wheel with the open firmware. Start the companion with --simulate to try the settings "
                                     "on a simulated one.")
        if self.updates and self.updates.busy:
            return _reply(503, error="The firmware is being updated. The settings come back after that.")
        try:
            firmware, now = self.settings.load()
        except identity.NotOurs as exc:
            return _reply(503, error=str(exc))
        except fmt.SettingsError as exc:
            return _reply(502, error=f"the wheel's settings can't be read: {exc}")
        return _reply(200, simulated=self.settings.simulated, firmware=str(firmware), settings=fmt.to_dict(now),
                      defaults=fmt.to_dict(fmt.Settings()),
                      choices={"buttons": fmt.BUTTONS, "dials": fmt.DIALS, "toggles": fmt.TOGGLES,
                               "media": list(fmt.MEDIA), "spare": fmt.SPARE_BUTTONS,
                               "game_buttons": fmt.GAME_BUTTONS, "binds": fmt.BINDS})

    def post(self, path: str, body: bytes) -> tuple[int, str, bytes]:
        if path not in ("/api/settings", "/api/settings/check", "/api/firmware", "/api/beamng"):
            return _reply(404, error="not found")
        try:
            data = json.loads(body)
        except (ValueError, RecursionError):
            return _reply(400, error="not JSON")
        if not isinstance(data, dict):
            return _reply(400, error="expected an object")
        if path == "/api/beamng":
            try:
                return _reply(200, message=self.beamng.set_up()) if self.beamng else _reply(503, error="BeamNG wasn't found.")
            except GameProblem as exc:
                return _reply(409, error=str(exc))
        if path == "/api/firmware":
            if self.updates is None:
                return _reply(503, error="Updates need the app on Windows, with a real wheel.")
            try:
                self.updates.start(str(data.get("goal")), str(data.get("part", "wheel")))
            except (UpdateProblem, OSError) as exc:
                return _reply(409, error=str(exc))
            return _reply(200, started=True)
        try:
            new = fmt.from_dict(data.get("settings"))
            if path.endswith("/check"):
                return _reply(200, settings=fmt.to_dict(new))
            if self.settings is None:
                return _reply(503, error="no wheel with the open firmware")
            if self.updates and self.updates.busy:
                return _reply(503, error="the firmware is being updated")
            saved = self.settings.save(new, fmt.from_dict(data.get("expected")))
        except fmt.SettingsError as exc:
            return _reply(400, error=str(exc))
        except identity.NotOurs as exc:
            return _reply(503, error=str(exc))
        except SettingsChanged as exc:
            return _reply(409, error=str(exc), settings=fmt.to_dict(exc.current))
        except SettingsNotSaved as exc:
            return _reply(502, error=str(exc))
        return _reply(200, settings=fmt.to_dict(saved))


def _reply(status: int, **body) -> tuple[int, str, bytes]:
    return status, "application/json", json.dumps(body).encode()


class _Server(ThreadingHTTPServer):
    allow_reuse_address = sys.platform != "win32"  # Windows would let two apps share the port
    daemon_threads = True


class _Handler(BaseHTTPRequestHandler):
    companion: Companion

    def _local(self) -> bool:
        """Only this computer's own pages: other sites can point a name at 127.0.0.1."""
        port = self.server.server_address[1]
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in hosts and (origin is None or origin in {f"http://{h}" for h in hosts})

    def do_GET(self) -> None:  # noqa: N802 (http.server API)
        if not self._local():
            return self._answer(*_reply(403, error="open the companion at 127.0.0.1"))
        self._answer(*self.companion.handle(self.path.split("?", 1)[0]))

    def do_POST(self) -> None:  # noqa: N802
        self.close_connection = True  # an unread body must not become the next request
        if not self._local():
            return self._answer(*_reply(403, error="open the companion at 127.0.0.1"))
        # Another site can't send this type without asking first, and we never agree.
        if self.headers.get_content_type() != "application/json":
            return self._answer(*_reply(415, error="expected JSON"))
        length = self.headers.get("Content-Length", "")
        if not (length.isascii() and length.isdigit()) or int(length) > MAX_BODY:
            return self._answer(*_reply(413, error="too big, or no length"))
        self._answer(*self.companion.post(self.path.split("?", 1)[0], self.rfile.read(int(length))))

    def _answer(self, status: int, ctype: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:  # keep the console quiet
        pass


def make_server(companion: Companion, host: str = "127.0.0.1", port: int = 8765
                ) -> ThreadingHTTPServer:
    handler = type("Handler", (_Handler,), {"companion": companion, "timeout": 10})
    return _Server((host, port), handler)
