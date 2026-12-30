# Checkpoint — 2026-12-30 — W5 variants

Workstream W5 of docs/research-plan.md.

## Implemented

- docs/firmware/variants.md; EV-127.

## Verified

- PS5 pedals identical to PC; config/show/shifter/rim/base differ; base keeps the
  same header/vector table but 75.7% of bytes differ (separate build).
- Embedded [0x42000:0x48000) image has the pedals reset vector and 63% byte
  match to the standalone pedals image.

## Open

- Decompile the embedded image; PS5 base semantic diff; embedded image's role.
