# Checkpoint — 2026-12-30 — 0x123 family in the pedals firmware

Static continuation (aggregator hunt, second candidate).

## Implemented

- docs/firmware/pedals.md section; EV-143.

## Verified

- Pedals firmware has a 0x123 parser (subfields 0x202 / 0xf0f) and a 12-byte
  0x123 frame builder (sent via FUN_08012f58).

## Open

- Which board actually emits the ARM USART3 55-byte composite; radio vs pedals
  vs another.
