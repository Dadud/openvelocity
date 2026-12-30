# ARM USART2 bridge (W1 continuation)

Static reading of the USART2 TX/RX helpers and their users.

## USART2 output path: a 20-slot message queue

- Queue storage 0x2000a9c4, 0xff-stride slots (20 slots: 0x13 max index);
  head/tail/count bytes at 0x20000b68/0x20000b6e/0x20000b6f
  (`DAT_0801e62c`, `DAT_0801e648`, `DAT_0801e664`).
- `FUN_0801e51c(buf, len)` = push (copies len bytes + length byte per slot).
- `FUN_0801e5c6()` = pop + send through `FUN_0801e44a` (USART2 TX).
- Heavy pushers: `FUN_08025c18` (102 sites — a 54 KB state machine),
  `FUN_08026566` (55 sites — a 64 KB state machine), `FUN_08025bb6` (5),
  plus the 0x08025xxx-0x08027xxx command cluster and the `$Z` parser below.
- So USART2 is a downstream message channel shared by many ARM subsystems.

## The `$Z` command sub-parser (FUN_08012004)

- Frame check: `buf[0] == '$'`, `buf[2] == 'Z'`, `buf[3] == 0xA5`; `buf[1]`
  is a length, `buf[4]` a length too; `buf[5]` is an opcode (0x82, 0x83, …).
  Length >= 10 required.
- It is **not** a UART parser: its callers are in the USB path —
  `FUN_0801badc` (USB dispatcher) → `FUN_08011802` for a specific command
  (`byte+4 == 0xDA` region) calls `FUN_08012004(param_1+4, param_1[3])`, and
  `FUN_08021e90` calls it on buffer 0x2000c704. Replies from this parser
  are pushed through `FUN_0801e51c` → the USART2 queue.
- Reading: some host USB commands are bridged to the USART2 peer (the base
  relays them and returns the reply).

## USART2 input path (recap)

- RX DMA into a 254-byte window (0x2000a8c6), copy buffer 0x2000bdb0,
  callback pointer at 0x20000b70 → function 0x080109d8 (hand-disassembled):
  only in state 5 with the update flag clear does it take the 0xAA-01
  handshake (`len>=8, buf[4]==0, buf[5]==0xAA, buf[6]==1`); it also parses a
  9-byte `83 19 99` message with a 16-bit value; otherwise → `FUN_08025718`.
- The USART2 peer is still unidentified; candidates so far: the RMD display
  bridge or the BLE module (part 1). Not proven either way.
