"""Record BeamNG's force feedback next to what the wheel reports, to catch a shut-off.

    python tools/beamng/record.py [--steps 50,70,85,100] [--every SECONDS]
    python tools/beamng/record.py --set PERCENT      # change the force cap while recording

It listens to the wheel and never sends it anything. The force comes from BeamNG, through the
game's own local connector (http://127.0.0.1:29292/mcp). A small logger runs inside the current
car until that car is reloaded; no game file is changed. The force cap can only go below
the player's own setting, never above it. Recordings go to generated/beamng/ and stay out of git.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import socket
import threading
import time
import urllib.request

from openvelocity import wheel

URL = "http://127.0.0.1:29292/mcp"
PORT = 29377
OUT = Path(__file__).resolve().parents[2] / "generated" / "beamng"

LOGGER = r"""
if not ovlog then
  local u = require('libs/luasocket/socket.socket').udp()
  u:settimeout(0)
  ovlog = {limit = hydros.wheelFFBForceLimit, cap = 1}
  local step, frame, last, buf = hydros.update, hydros.updateGFX, nil, {}
  hydros.update = function(dt)
    step(dt)
    local f = hydros.forceAtDriver
    if f ~= last and #buf < 400 then
      last = f
      buf[#buf + 1] = string.format('%.4f,%.3f,%.4f', os.clockhp(), f, electrics.values.steering_input or 0)
    end
  end
  hydros.updateGFX = function(dt)
    frame(dt)
    hydros.wheelFFBForceLimit = ovlog.limit * ovlog.cap
    u:sendto(string.format('F|%.4f|%.3f|%.3f|%.2f|%.2f|%.2f|%.0f|%s', os.clockhp(), hydros.curForceLimit,
      hydros.wheelFFBForceCoef, electrics.values.airspeed or 0, sensors.gx or 0, sensors.gy or 0,
      beamstate.damage or 0, table.concat(buf, ';')), '127.0.0.1', PORT)
    buf = {}
  end
end
ovlog.cap = CAP
return ovlog.limit
"""


class Game:
    def __init__(self) -> None:
        self.session, self.count = None, 0
        self.call("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                 "clientInfo": {"name": "force-recorder", "version": "1"}})

    def call(self, method: str, params: dict) -> dict:
        self.count += 1
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        body = json.dumps({"jsonrpc": "2.0", "id": self.count, "method": method, "params": params}).encode()
        with urllib.request.urlopen(urllib.request.Request(URL, body, headers), timeout=5) as reply:
            self.session = reply.headers.get("Mcp-Session-Id") or self.session
            return json.loads(reply.read())

    def inject(self, percent: float) -> dict:
        """Start the logger in the player's car, or just change the cap if it runs already."""
        cap = min(max(percent, 0.0), 100.0) / 100
        code = LOGGER.replace("PORT", str(PORT)).replace("CAP", f"{cap:.3f}")
        return self.call("tools/call", {"name": "run_lua_vehicle", "arguments": {"code": code}})

    def message(self, text: str) -> None:
        self.call("tools/call", {"name": "show_message", "arguments": {
            "text": text, "category": "ovlog", "ttl": 8}})


class Recorder:
    def __init__(self, path: Path) -> None:
        self.file, self.lock, self.start = path.open("w", encoding="utf-8"), threading.Lock(), time.perf_counter()
        self.stop, self.gone, self.back = threading.Event(), None, None
        self.reports = 0

    def now(self) -> float:
        return round(time.perf_counter() - self.start, 5)

    def write(self, kind: str, **data) -> None:
        line = json.dumps({"t": self.now(), "kind": kind, **data})
        with self.lock:
            self.file.write(line + "\n")
            if kind != "wheel" and kind != "force":
                self.file.flush()
                print(line, flush=True)

    def listen(self) -> None:
        """The wheel, reopened whenever it comes back."""
        while not self.stop.is_set():
            try:
                found = wheel.find_wheel()
                if self.gone is not None and self.back is None:
                    self.back = self.now()
                self.write("wheel_present")
                last = None
                for _, report in wheel.read_reports(found, timeout_ms=100):
                    if self.stop.is_set():
                        return
                    if report is None:
                        self.write("wheel", quiet=True)
                    elif report != last:
                        last, self.reports = report, self.reports + 1
                        self.write("wheel", hex=report.hex())
            except Exception as error:  # any failure here means the wheel went away
                if self.gone is None or self.back is not None:
                    self.gone, self.back = self.now(), None
                    self.write("wheel_gone", error=type(error).__name__)
                self.stop.wait(0.25)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--steps", default="100", help="force caps to go through, in percent of the player's setting")
    parser.add_argument("--every", type=float, default=150, help="seconds above 3 m/s before the next step")
    parser.add_argument("--set", type=float, help="tell a running recorder to use this cap")
    parser.add_argument("--minutes", type=float, default=60)
    args = parser.parse_args()
    out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    if args.set is not None:
        out.sendto(f"CAP|{args.set}".encode(), ("127.0.0.1", PORT))
        return 0
    out.bind(("127.0.0.1", PORT))
    out.settimeout(0.5)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / time.strftime("force-%Y%m%d-%H%M%S.jsonl")
    log, game, cap = Recorder(path), Game(), 0.0
    steps = [float(s) for s in args.steps.split(",")]
    cap, driven, moving = steps.pop(0), 0.0, None
    print(path, flush=True)

    def change(percent: float) -> None:
        nonlocal cap
        cap = min(max(percent, 0.0), 100.0)
        try:
            game.inject(cap)
            game.message(f"Force cap {cap:.0f}%")
            log.write("cap", percent=cap)
        except OSError as error:  # the next restart of the logger applies it
            log.write("game_unreachable", error=type(error).__name__)

    log.write("start", cap=cap, reply=game.inject(cap).get("result"))
    threading.Thread(target=log.listen, daemon=True).start()
    heard, tried, frames, note = time.monotonic(), time.monotonic(), 0, time.monotonic()
    try:
        while log.now() < args.minutes * 60:
            try:
                data = out.recv(65535).decode()
            except (TimeoutError, ConnectionError):
                data = ""
            if data.startswith("CAP|"):
                change(float(data[4:]))
            elif data.startswith("F|"):
                heard, frames = time.monotonic(), frames + 1
                log.write("force", frame=data[2:])
                fast = float(data.split("|")[4]) > 3  # metres a second: count real driving only
                driven += min(heard - moving, 0.5) if fast and moving is not None else 0.0
                moving = heard if fast else None
                if steps and driven >= args.every:
                    driven = 0.0
                    change(steps.pop(0))
            if time.monotonic() - max(heard, tried) > 3:  # paused, or the car was reloaded
                tried = time.monotonic()
                try:
                    game.inject(cap)
                    log.write("logger_restarted")
                except OSError as error:
                    log.write("game_unreachable", error=type(error).__name__)
            if time.monotonic() - note > 30:
                note = time.monotonic()
                log.write("alive", frames=frames, reports=log.reports, cap=cap, driven=round(driven))
            if log.gone is not None and (log.back is not None and log.now() - log.back > 5
                                         or log.now() - log.gone > 180):
                break  # caught one: keep a little of what follows, then finish
    except KeyboardInterrupt:
        pass
    finally:
        try:
            game.inject(100)  # give the player's own force back
        except OSError:
            pass
        log.stop.set()
        time.sleep(0.3)
        log.write("end", wheel_gone=log.gone, wheel_back=log.back)
        log.file.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
