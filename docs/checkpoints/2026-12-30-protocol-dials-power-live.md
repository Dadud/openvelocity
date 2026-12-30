# Checkpoint — 2026-12-30 — D1-D3 / POWER / K-DRIVE live session

Owner turned each dial one detent each way, then pressed POWER and K-DRIVE, with
a passive HID capture running.

## Implemented

- docs/protocol/tuner-report-layouts.md section; EV-144.

## Verified

- D1 switches active profile slot 0<->1; heartbeat byte 17 = slot (0->1 seen);
  Tuner re-reads 67 81 e0 <slot> pages after the change.
- D2/D3/POWER/K-DRIVE cause no report 0x01 and no heartbeat change.
