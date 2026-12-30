# ARM (part 4) semantics — W3 pass

Progress notes for W3 of the research plan. Verified items carry evidence
IDs; unverified ones are listed as open.

## Flash API (verified, EV-123)

- `FUN_08024e34(ms)` — polls the flash controller status register (FLASH base
  0x40022000, pool words) with a timeout; returns the status.
- `FUN_08024fc2(dst, halfword)` — programs one 16-bit halfword: waits for
  status 4, sets FLASH_CR bit 0 (PG), writes the halfword, clears the bit.
- `FUN_0801f81c(dst, src, n)` — writes n halfwords in a loop via 0x08024fc2.
- `FUN_0801f85a(dst, src, len)` — erase + program block wrapper (its callers
  include the 67 64 handler and the gate-arming routine, EV-109/111).
- Block-write call sites (all write 0x78 = 120-byte records unless noted):
  - `FUN_0801479e` (gate arming; EV-111)
  - `FUN_080212b8` (67 64 boot handler; EV-109)
  - `FUN_0801f0aa` — two writes: 0x78 bytes to DAT_0801f334 and **0x40f (1,039)
    bytes** to DAT_0801f318 (largest flash write in the image: a settings or
    profile block candidate)
  - `FUN_080260fe` — three 0x78-byte writes (uVar26, DAT_08026774 ×2,
    DAT_080272cc)
  - `FUN_08021baa` — one 0x78-byte write
  - `FUN_0801f916` — one write
- So the ARM does persist records to its own flash; the 1,039-byte block from
  FUN_0801f0aa is the primary settings-profile candidate. Exact content and
  triggers: open.

## Command dispatch (round-up, EV-124)

- Dispatcher `FUN_0801badc` switches on the message ID (payload byte 1 of the
  received EP2 packet). Across passes the observed IDs are: 0, 1, 4, 5, 6, 8,
  9, 0x23, 0x24, 0x26 (exhaustive re-read of the body this pass) plus the
  0x30 / 0xa0 / 0xb0 / 0xf0 members noted in EV-070/EV-108.
- The ID ↔ Tuner command map is not fully assigned: 0xa0 sets the update-style
  state snapshot (EV-070); 0x64 (`67 64`) is handled outside the dispatcher
  (EV-109); the rest remain open.

## Register-write helper and its call sites (EV-125)

- `FUN_08012568(address, u16)` builds a two-byte payload and pushes it through
  the wait-flag/send primitives `FUN_08023950` / `FUN_08023844`; the first byte
  is `(address << 1) & 0xfe` — a 7-bit register address on a two-wire bus. It
  is a small register writer for a companion device, not the DGUS display
  bridge protocol itself.
- 143 call sites; 53 distinct constant addresses (0x10–0x3a): heaviest users
  `FUN_08012e94` (65 sites) and `FUN_0801479e` (47), then the dispatcher
  `FUN_0801badc` (10). Address → meaning table: open.

## Still open in W3

- Heartbeat/status builder (`67 81 01`) — not identified in this pass.
- USB feature reports 0x05/0x06/0x07 — no handling located yet.
- Power-button/menu hook points (owner request: SELECT latch, power button) —
  not located yet; needs the menu state machine mapped after the 0x2000a2ac
  struct consumers are resolved (W1 leftover).
