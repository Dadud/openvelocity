# Checkpoint — 2026-12-30 — companion web app (T3)

**Session:** 2026-12-30 (P2 — companion application interface)
**Operator:** owner instruction; work performed by Hermes agent.

## Implemented

- `openvelocity companion [--port N] [--dash PNG]`: a local web app on
  127.0.0.1 built only on existing read-only modules (`wheel.read_reports`,
  `race_reports`, `monitor`, `wheel_info`, `health`, `skin_preview`).
- Pages: versions, live controls (axes as bars, pressed buttons, dials, hat),
  setting changes the wheel announces by itself (EV-087/EV-089), health, and a
  dash preview image at `/dash.png`.
- `companion.py` separates pure request handlers from the stdlib
  `ThreadingHTTPServer`; the reader thread reuses the monitor's decoders.

## Verified

- 212 tests pass (8 new): handler routing, decoding through the reader thread,
  settings-change surfacing, dash route, server smoke test, error paths.
- No device write anywhere: `tests/test_no_write_paths.py` unchanged and green
  (the companion only reads).

## Owner check pending

- Point a browser at the URL with the wheel connected; confirm the live view
  and that a dash preview built via `tools/dashboard/build_demo.py` renders at
  `/dash.png` with `--dash`.

## Next

- T2 (claude): menu/panel-button handling.
