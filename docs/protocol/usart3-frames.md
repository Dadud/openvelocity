# ARM USART3 frames and the state struct (W1 continuation)

Static reading of `FUN_08018fce` (USART3 init), `FUN_08019346` (USART3 TX),
`FUN_08019dd2` (USART3 parser) and `FUN_08016c64` (report 0x01 builder).

## USART3 hardware wiring in the ARM

- Base 0x40004800. Init `FUN_08018fce`: TX through DMA1 channel 2 into
  0x2000a16c (16-byte window, sent by `FUN_08019346`), RX through DMA1
  channel 3 into 0x2000a1ec (0x40 = 64-byte window). The parser reads its
  working copy at 0x2000a22c.
- DMA1 assignment on the ARM is now complete: ch2/ch3 = USART3, ch4/ch5 =
  USART1, ch6/ch7 = USART2 (plus ch1 for the generic block helper).

## The composite frame (parsed by FUN_08019dd2)

A received USART3 buffer holds stacked sub-blocks; each is validated by its
own byte-sum and copied into the state struct **0x2000a2ac** (aliases
`DAT_0801a858`, `DAT_08016ed8`, `DAT_08019f54`, `DAT_08016ed0` … 17 aliases):

| Offset in buffer | Block | Size | Check | Lands in state |
|---|---|---|---|---|
| +0x00 | `0x0124` | 21 (0x15) copied | sum(0xE) vs checksum byte | state+0x00..0x14 |
| +0x15 | `0x0123` or `0x1123` | 12 (10 summed + u16) | sum(10) == u16 at block+0xA | state+0x15..0x20 |
| +0x21 | `0x3680` | 10 (8 summed + u16) | sum(8) == u16 at block+8 | state+0x21..0x2A |
| tail | — | — | `state+0x35 == 2` / byte 0x1b == 2 condition | state+0x2D..0x37 |
| — | `0x0224` | 21 | sum(0x13) == u16@0x13 | clears/latches flags |
| — | `0x0A24` | — | header only | clears a flag |

- 0x123 block details: u16 at block+2 in {0x100,0x101}; three u16 values at
  block+4, +6, +8 go to globals 0x20000888/8A/8C; a 5 s timeout clears the
  stored block. A 0x1123 header (vs 0x0123) sets a distinct flag.
- 0x3680 block: copied verbatim; a 5 s timeout clears it; calls FUN_08019386.

## The report-builder join (FUN_08016c64 reads state 0x2000a2ac)

| Report field | Source in state (OR'ed with the 0x125 payload bytes) |
|---|---|
| report[0x12] bits 4-7, report[0x13] bits 0-3 (T1-T4, T5, B1-B3) | byte `state+0x23` — i.e. **byte 2 of the 0x3680 block** (= frame[2] if the block starts at +0x21) |
| report[0x13] bit 4 (B4) | `state+0x12` bit 0 (= byte 0x12 of the 0x124 block) |
| two further fields | `state+0x25` (byte 4 of 0x3680) and `state+0x27` (byte 6 of 0x3680) |
| another | `state+0x35` via FUN_08016ada, `state+0x13` |

So the 0x3680 block has the same 10-byte shape as the part-3 panel frame
(EV-116: bytes 2-3 button bits, 4-6 dial bytes, 8-9 = u16 sum of bytes 0-7),
and its byte 2 feeds the T/B report bits. Detail 1 and 8 do not line up:
the ARM expects the block header to be 0x3680, while no part-3 code writes
the frame buffer's bytes 0-1 (they stay 0x0000 in the buffer as far as the
decompiled writers go). Candidate link, not proven.

## Consequence for the button names

- ARM side fully verified: state bit k -> report bit -> button number
  (byte*8+bit): T1=148, T2=149, T3=150, T4=151, T5=152, B1=153, B2=154,
  B3=155 (via state+0x23 bits 0-7), B4=156 (via state+0x12 bit 0).
- Panel side verified: part-3 frame bits -> pins (EV-107).
- Still missing: proof that the 0x3680 block is the part-3 frame (header
  bytes never written in part 3), and mapping the two frame[3] bits
  (frame[3] bit0 / bit7) to their report consumers (state+0x24 is not read
  by the builder in the text found).

## Frame classifier (EV-133)

`FUN_08018e94(ptr)` returns 1 for a frame whose first u16 is one of
{0x0124, 0x0224, 0x0A24, 0x0123, 0x1123, 0x3680} — the numeric frame family
seen on the USART3 buffers — **or** whose first bytes are ASCII-class:
`'P'` with byte1==0x01, `'Q'`/`'R'` with byte1<8, `'S'` with byte1 in
{'A','E','F',0x86}. So the same link family carries both the numeric-header
frames and a P/Q/R/S-prefixed class. No decompiled caller was found
(indirect/pointer use). Still open: which physical device this link carries.

## Live press confirmation (EV-138)

Owner pressed the panel controls one at a time while a passive HID capture ran
(generated/captures/panel-press-1.jsonl, local): T1-T5 toggles up then down,
then B1-B4 pressed once each. Each action produced the expected single-bit
change in report 0x01 and nothing else changed:

| Action | Report byte (incl. ID) | Bit | Button number |
|---|---|---|---|
| T1 | 18 | 4 | 148 |
| T2 | 18 | 5 | 149 |
| T3 | 18 | 6 | 150 |
| T4 | 18 | 7 | 151 |
| T5 | 19 | 0 | 152 |
| B1 | 19 | 1 | 153 |
| B2 | 19 | 2 | 154 |
| B3 | 19 | 3 | 155 |
| B4 | 19 | 4 | 156 |

Combined with EV-131 (state+0x23 bits 0-7 -> report bits for T1-T4/T5/B1-B3,
state+0x12 bit0 -> B4) the name chain is closed on the ARM side:
state+0x23 bit0..7 = T1,T2,T3,T4,T5,B1,B2,B3 and state+0x12 bit0 = B4.
The remaining link is still the frame header question: if the 0x3680 block is
the part-3 frame, then part-3 frame[2] bit k = that same name in bit order
(PB14/..., see EV-107 pin table).
