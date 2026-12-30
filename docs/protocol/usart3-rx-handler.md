# ARM USART3 RX-complete handler (EV-140, EV-141)

Hand-disassembled from the ARM image; **not** in the Ghidra pseudocode
(0x08019150..0x08019244). This is the missing piece that moves USART3 DMA data
into the parser buffer and gated it on frame length.

## Flow (function at 0x08019150)

1. Check USART3 (0x40004800) error flags through FUN_08024bf4(base, 8/4/2): if
   set -> FUN_08018f5c (clear + rearm) and return.
2. `FUN_08024c08(0x40004800, 0x424)` must be non-zero (data ready), else return.
3. Stop DMA channel 3 (0x40020030); received length = 0x40 - remaining count
   (FUN_08023280) -> stored at 0x20000763; timestamps via FUN_080139dc into
   0x20000850 / 0x2000084c.
4. Acceptance (three ways, in order):
   - `FUN_08018f42()` true = OR of bytes at 0x20000c0b, 0x200001e8, 0x20000244
     -> copy (any length).
   - else `len == 0x37` (55 bytes) and `FUN_08018e94(rx)` (classifier: 0x124 /
     0x224 / 0xa24 / 0x123 / 0x1123 / 0x3680 headers, or P/Q/R/S prefixes)
     -> copy.
   - else byte at 0x20000244 != 0 and `FUN_08018f22(rx, len)` = len >= 3 and
     first bytes `82 05 77` -> copy.
5. Copy: `FUN_0802bfa0(0x2000a22c, 0x2000a1ec, len)`; set flag 0x20000760 = 1;
   timestamp into 0x20000764. If no branch accepted -> len and flag cleared.
6. Re-arm: drain USART3 SR+DR; restart DMA ch3 with count 0x40; reset counters
   at 0x20000750/0x20000752; enable channel.

## Consequences

- The **normal USART3 frame is 55 bytes (0x37)**. That is exactly the layout the
  parser FUN_08019dd2 expects: block `0x124` at +0x00 (21 B), `0x123/0x1123`
  at +0x15 (12 B), `0x3680` at +0x21 (10 B = the part-3 panel frame, EV-139),
  then tail fields to +0x37.
- So the USART3 peer is a **single device sending 55-byte composite frames that
  embed the panel frame** at +0x21. Part 3's own only queue push is the 10-byte
  frame (whole-binary BL scan: push FUN_08013cc4 has one caller 0x08010588 =
  FUN_080104d4) -> the peer is not part 3; it is an aggregator that embeds the
  VCU frame (or relays data from several modules).
- A second accepted form is a frame starting `82 05 77` (accepted only while
  0x20000244 != 0); `82` + `05 77` has the shape of a DGUS "write VP 0x0577"
  payload prefix; significance open.

## Corrections

- EV-134 said FUN_08018e94 had no callers (from a BL scan that silently failed
  on Capstone's '#' prefix). It has exactly one caller: 0x080191e0, inside this
  handler. EV-134 is corrected by EV-140.
