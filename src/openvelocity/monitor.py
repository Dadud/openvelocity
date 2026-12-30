"""Live steering, pedal and button monitor for the `monitor` command. Listens only.

Field names come from the stock Tuner's code (EV-075). An owner session confirmed the ones
listed in docs/protocol/tuner-report-layouts.md; the rest are labels, not proven controls.
"""

from __future__ import annotations

import json
import time
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import TextIO

from . import race_reports


_DPAD_BUTTONS = {"UP1", "DOWN1", "LEFT1", "RIGHT1"}


@dataclass(frozen=True)
class Change:
    """A profile or setting change the wheel announced by itself."""

    text: str
    record: dict


class _Settings:
    """Turns state and settings messages into changes, compared with what was seen before."""

    def __init__(self) -> None:
        self.slot: int | None = None
        self.pages: dict[int, dict[str, int]] = {}

    def feed(self, report: bytes) -> Change | None:
        state = race_reports.decode_state(report)
        if state:
            before, self.slot = self.slot, state.active_slot
            if before in (None, self.slot):
                return None
            return Change(f"profile slot {before} -> {self.slot}", {"slot": self.slot, "previous_slot": before})
        page = race_reports.decode_settings(report)
        if page is None:
            return None
        slot, values = page
        before, self.pages[slot] = self.pages.get(slot), values
        if before is None:  # the first page says what the settings are, not which one changed
            return Change(f"settings received for slot {slot}; later changes are shown by name",
                          {"slot": slot, "settings": values})
        changed = {k: [before[k], v] for k, v in values.items() if v != before[k]}
        if not changed:
            return None
        return Change(f"slot {slot}: " + ", ".join(f"{k} {a} -> {b}" for k, (a, b) in changed.items()),
                      {"slot": slot, "changed": changed})


def updates(reports: Iterable[tuple[float, bytes | None]], seconds: float | None = None
            ) -> Iterator[tuple[float, race_reports.Controls | Change]]:
    """Yield decoded controls and settings whenever they change; stop after `seconds` if given."""
    last, settings = None, _Settings()
    for elapsed, report in reports:
        if seconds is not None and elapsed >= seconds:
            return
        controls = race_reports.decode_controls(report) if report else None
        if controls is not None and controls != last:
            last = controls
            yield elapsed, controls
        elif report and (change := settings.feed(report)):
            yield elapsed, change


def as_record(elapsed: float, controls: race_reports.Controls | Change) -> dict:
    if isinstance(controls, Change):
        return {"t": elapsed, **controls.record}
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
    """Print updates and return how many were seen.

    JSON prints every change, one object per line. Text prints every change as a line, or
    with `live` redraws a single line at most 30 times a second."""
    count, drawn, width, pending = 0, float("-inf"), 0, None
    try:
        for elapsed, controls in updates(reports, seconds):
            count += 1
            if as_json:
                print(json.dumps(as_record(elapsed, controls)), file=out, flush=True)
                continue
            if isinstance(controls, Change):
                if live and pending is not None:
                    out.write("\r" + pending.ljust(width))
                    drawn, pending = clock(), None
                if live and drawn != float("-inf"):
                    out.write("\n")
                print(controls.text, file=out, flush=True)
                width = 0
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
