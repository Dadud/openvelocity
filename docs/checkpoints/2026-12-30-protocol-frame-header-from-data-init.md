# Checkpoint — 2026-12-30 — 0x3680 header from the .data initializer

Static continuation (option C). Part-3 startup path and init table decoded.

## Implemented

- docs/protocol/usart3-frames.md section; EV-139.

## Verified

- Part-3 reset path -> IAR-style init table (2 entries; decompressor fn 0x0801665c).
- Block 1 decodes exactly (556 B, ends at 0x080168c4); frame buffer 0x2000006c
  starts with 80 36 -> header 0x3680 is a .data constant.
- Hence the ARM 0x3680 block is the part-3 frame; pin->name for the 8 bits of
  frame[2] (T1..B3) is now derived; frame[3] bits and B4's pin remain open.
