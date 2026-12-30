# Checkpoint — 2026-12-30 — Tuner live walk (owner-authorized)

Live, owner-authorized session: wheel on, Tuner driven via computer-use, passive
HID capture alongside.

## Implemented

- docs/tuner-app-map.md live section; EV-135, EV-136, EV-137.

## Verified (live)

- Only 10F5:7077 composite on the PC bus; other modules are behind the base hub.
- Full Tuner tab inventory and controls (per EV-136).
- 0x67 81 e0 <slot> <page> ReadProfile responses on the wire; slot0 page2
  = "Untitled 1"; slots 1-4 empty; 0-based slot index.
- 0x01 report bursts observed (small 16-bit value variation).

## Open

- Host->device wire capture (Tuner requests) needs USBPcap; page-1 payload
  field decode; the 0x01 value meaning.
