# Checkpoint — 2026-12-30 — W3 ARM (part 4) semantics pass

Workstream W3 of docs/research-plan.md. Static only.

## Implemented

- docs/protocol/arm-semantics.md; EV-123 (flash API + write sites),
  EV-124 (dispatcher IDs), EV-125 (register-writer helper + call sites).

## Verified

- Flash API (halfword program, block erase+program) and all 0x78/0x40f write
  call sites.
- Dispatcher message-ID set (partial mapping).
- FUN_08012568 is a 7-bit-register 2-byte writer with 143 call sites,
  53 distinct addresses; not the DGUS bridge.

## Open (still in W3)

- Heartbeat builder; feature reports 05/06/07; power-button/menu hook points;
  VP/register address meanings; which record FUN_0801f0aa persists and when.

## Next

- W4: other images (part 2, part 1, rim, pedals, shifter).
