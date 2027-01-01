"""Local web companion: versions, live controls, health, dash preview and open-firmware settings.

Stdlib server on 127.0.0.1; every device interaction is a HID read via the same
code path as the `monitor` command. Settings go to a simulated wheel only. There is no
device write anywhere in this module (tests/test_no_write_paths.py guards that).
"""
from __future__ import annotations

import json
import threading
from collections import deque
from collections.abc import Iterable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import identity, monitor, wheel
from . import race_reports
from . import settings as fmt
from .companion_page import SETTINGS_HTML
from .open_wheel import SettingsChanged, SettingsNotSaved, SettingsStore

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

    def set_error(self, message: str) -> None:
        with self._lock:
            self.error = message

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
                 open_firmware_seen: bool = False):
        self.latest = latest
        self.info_fn = info_fn
        self.health_fn = health_fn
        self.dash_png = dash_png
        self.settings = settings
        self.open_firmware_seen = open_firmware_seen

    def handle(self, path: str) -> tuple[int, str, bytes]:
        if path in ("/", "/index.html"):
            return 200, "text/html; charset=utf-8", build_html().encode()
        if path == "/settings":
            return 200, "text/html; charset=utf-8", SETTINGS_HTML.encode()
        if path == "/api/settings":
            return self._settings()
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
            return _reply(503, error=("This wheel looks like it runs OpenVelocity, but changing a real wheel isn't "
                                      "allowed yet. " if self.open_firmware_seen else "No wheel with the open firmware. ")
                          + "Start the companion with --simulate to try the settings on a simulated one.")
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
        if path not in ("/api/settings", "/api/settings/check"):
            return _reply(404, error="not found")
        try:
            data = json.loads(body)
        except (ValueError, RecursionError):
            return _reply(400, error="not JSON")
        if not isinstance(data, dict):
            return _reply(400, error="expected an object")
        try:
            new = fmt.from_dict(data.get("settings"))
            if path.endswith("/check"):
                return _reply(200, settings=fmt.to_dict(new))
            if self.settings is None:
                return _reply(503, error="no wheel with the open firmware")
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


def build_html() -> str:
    return """<!doctype html>
<html><head><meta charset="utf-8"><title>OpenVelocity Companion</title>
<style>
 body{background:#12141a;color:#e8eaed;font-family:system-ui,sans-serif;margin:0;padding:1.2rem}
 h1{font-size:1.3rem;margin:0 0 1rem} h2{font-size:1rem;color:#9fd0a8}
 .grid{display:grid;grid-template-columns:1fr 1fr;gap:1rem;max-width:60rem}
 .card{background:#1b1e26;border:1px solid #2a2e3a;border-radius:8px;padding:0.9rem}
 .bar{height:10px;background:#2a2e3a;border-radius:5px;overflow:hidden;margin:2px 0 8px}
 .bar>div{height:100%;background:#5aa56a}
 .neg>div{background:#c05a5a}
 .chips span{display:inline-block;background:#242835;border-radius:4px;padding:2px 8px;margin:2px}
 .change{color:#c8d8c8;font-size:0.9rem}
 .err{color:#e08080}
 img{max-width:100%;border-radius:6px}
</style></head><body>
<h1>OpenVelocity Companion <small style="color:#777;font-size:0.8rem">listens only</small></h1>
<p><a href="/settings" style="color:#9fd0a8">Open-firmware settings</a></p>
<div class="grid">
 <div class="card"><h2>Versions</h2><pre id="info">loading…</pre></div>
 <div class="card"><h2>Live controls</h2><div id="live">waiting for a control…</div><div id="media" hidden></div>
  <h2 style="margin-top:1rem">Setting changes</h2><div id="changes" class="change">—</div></div>
 <div class="card"><h2>Health</h2><pre id="health">loading…</pre></div>
 <div class="card"><h2>Dash preview</h2><img id="dash" src="/dash.png" alt="no dash preview"></div>
</div>
<script>
async function j(u){const r=await fetch(u);return {ok:r.ok,body:await r.json()}}
async function tick(){
 try{const {ok,body}=await j('/api/state');const L=document.getElementById('live');
  if(body.error){L.innerHTML='<span class="err">'+body.error+'</span>'}
  else if(body.controls){
   const s=body.controls.scaled;let h='';
   for(const k of ['steering','throttle','brake','clutch']){const v=s[k]??0;
    h+=k+': '+(v*100).toFixed(0)+'%<div class="bar'+(v<0?' neg':'')+'"><div style="width:'+
    Math.abs(v)*100+'%"></div></div>'}
   h+='<div class="chips">'+(body.controls.buttons||[]).join(' ')+'</div>';
   if(body.controls.hat)h+='<div>hat: '+body.controls.hat+'</div>';
   L.innerHTML=h;
  }
  const M=document.getElementById('media');M.hidden=!(body.media||[]).length;
  M.textContent='media keys: '+(body.media||[]).map(k=>k.replace('_',' ')).join(', ');
  document.getElementById('changes').textContent=body.changes.join(' | ')||'—';
  }catch(e){}
}
async function once(){
 try{const {ok,body}=await j('/api/info');
  document.getElementById('info').textContent=ok?JSON.stringify(body,null,1):body.error}
 catch(e){document.getElementById('info').textContent='wheel error'}
 try{const {ok,body}=await j('/api/health');
  document.getElementById('health').textContent=ok?JSON.stringify(body,null,1):body.error}
 catch(e){}
}
tick();once();setInterval(tick,1000);
</script></body></html>"""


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
    server = ThreadingHTTPServer((host, port), handler)
    return server
