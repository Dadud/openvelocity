# Checkpoint — 2026-12-30 — panel press confirmation (live)

Owner pressed T1–T5 (up/down) and B1–B4 while a passive HID capture ran.

## Implemented

- EV-138; mapping section added to docs/protocol/usart3-frames.md.

## Verified

- T1..T4 = report 0x01 byte 18 bits 4..7 = numbers 148..151.
- T5..B3 = byte 19 bits 0..3 = numbers 152..155; B4 = byte 19 bit 4 = 156.
- Each press flipped exactly one bit, cleared on release.

## Open

- 0x3680 block = part-3 frame proof (header bytes).
