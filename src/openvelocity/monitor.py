"""Live steering, pedal and button monitor for the `monitor` command. Listens only.

Field names come from the stock Tuner's code (EV-075). An owner session confirmed the ones
listed in docs/protocol/tuner-report-layouts.md; the rest are labels, not proven controls.
"""

from __future__ import annotations

import json
import time
from collections.abc import Iterable, Iterator
from typing import TextIO

from . import race_reports


_DPAD_BUTTONS = {"UP1", "DOWN1", "LEFT1", "RIGHT1"}


def updates(reports: Iterable[tuple[float, bytes | None]], seconds: float | None = None
            ) -> Iterator[tuple[float, race_reports.Controls]]:
    """Yield decoded controls whenever they change; stop after `seconds` if given."""
    last = None
    for elapsed, report in reports:
        if seconds is not None and elapsed >= seconds:
            return
        controls = race_reports.decode_controls(report) if report else None
        if controls is not None and controls != last:
            last = controls
            yield elapsed, controls


def as_record(elapsed: float, controls: race_reports.Controls) -> dict:
    return {"t": elapsed, "raw": controls.raw,
            "scaled": {k: round(v, 4) for k, v in controls.scaled.items()},
            "hat": controls.hat, "buttons": controls.button_names, "dials": controls.dials}


def as_line(controls: race_reports.Controls, raw: bool = False) -> str:
    def show(name: str) -> str:
        if raw:
            return f"{controls.raw[name]:6d}"
        return f"{controls.scaled[name] * 100:+6.1f}%" if race_reports.AXES.get(name, (0, False))[1] \
            else f"{controls.scaled[name] * 100:5.1f}%"

    fields = [("steer", "steering"), ("thr", "throttle"), ("brk", "brake"), ("clu", "clutch"),
              ("LP", "left_paddle"), ("RP", "right_paddle")]
    parts = [f"{label} {show(name)}" for label, name in fields]
    pressed = controls.button_names
    if controls.hat:  # the D-pad also sets four button bits; show it once
        pressed = [n for n in pressed if n not in _DPAD_BUTTONS] + [f"hat:{controls.hat}"]
    return "  ".join(parts) + "  " + (" ".join(pressed) or "-")


def run(reports: Iterable[tuple[float, bytes | None]], out: TextIO, *, seconds: float | None = None,
        as_json: bool = False, raw: bool = False, live: bool = False, clock=time.monotonic) -> int:
    """Print updates and return how many control states were seen.

    JSON prints every change, one object per line. Text prints every change as a line, or
    with `live` redraws a single line at most 30 times a second."""
    count, drawn, width, pending = 0, float("-inf"), 0, None
    try:
        for elapsed, controls in updates(reports, seconds):
            count += 1
            if as_json:
                print(json.dumps(as_record(elapsed, controls)), file=out, flush=True)
                continue
            line = as_line(controls, raw)
            if not live:
                print(line, file=out, flush=True)
            elif clock() - drawn < 1 / 30:
                pending = line
            else:
                out.write("\r" + line.ljust(width))
                out.flush()
                drawn, width, pending = clock(), max(width, len(line)), None
    except KeyboardInterrupt:
        pass
    finally:
        if live and count:
            if pending is not None:
                out.write("\r" + pending.ljust(width))
            out.write("\n")
            out.flush()
    return count
