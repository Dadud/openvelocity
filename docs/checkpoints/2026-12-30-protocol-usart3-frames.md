# Checkpoint — 2026-12-30 — USART3 frames and state-struct join

Continuation of W1 (open rows 1-3). Static only.

## Implemented

- docs/protocol/usart3-frames.md; EV-130 (USART3 wiring + composite frame
  parser), EV-131 (state-struct to report-builder join).

## Verified

- USART3 DMA wiring (TX ch2, RX ch3), parser FUN_08019dd2, state struct
  0x2000a2ac layout for the 0x124/0x123/0x3680 blocks.
- 0x3680 block byte 2 == state+0x23 == source byte for T1-T4/T5/B1-B3 in
  the report builder; B4 = state+0x12 bit 0; state+0x25/0x27 also read.

## Open

- Proof that the 0x3680 block is the part-3 frame (header bytes never
  written in part 3).
- Consumers of the two frame[3] bits; USART1/USART2 peer identity.
