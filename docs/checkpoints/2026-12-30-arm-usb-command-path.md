# Checkpoint — 2026-12-30 — ARM USB command path

**Session:** 2026-12-30 (Phase 1 — passive protocol evidence, native side)
**Operator:** user-directed; work performed by Hermes agent.

## What this covers

Static mapping of the ARM container's USB command path (EV-070), recorded here because
`docs/STATUS.md` is a snapshot and this is a separate checkpoint file.

## Findings

- `FUN_08020e66` receives a packet; the USB driver layer spans roughly
  0x08020ad6–0x08020e66 with transmit candidates FUN_0802009e / 0x08020344 /
  0x0802039e / 0x08020466 (each with its own literal pool).
- `FUN_0801badc` dispatches received host commands by first payload byte — observed
  cases 0x06, 0x23, 0x24, 0x26, 0x30 (with subfields and a 500 ms delay path), 0xa0
  (sets state +0x20, snapshots a tick to +0x5c, sets +0x24 = 3, delays 500 ms —
  consistent with an update-style flow), 0xb0, 0xf0 — updating a device-state record
  reached through DAT_0801bce0.
- `FUN_0801c57c` is the main loop: polls state flags (+0x13/+0x15/+0x19/+0x1c),
  compares a tick against a stored timestamp at +0x58 inside a 5000 ms window,
  range-checks the u16 at +0x2e against [59, 472], and calls the dispatcher.

## Confidence

Command-path structure verified statically; payload-byte meanings and the state-field
layout are inferred and not yet tied to live captures. These payload bytes are command
codes inside packets, not the descriptor's report IDs.

## Follow-up (same session): USB driver architecture (EV-071)

- IRQ poll `FUN_08020548` scans 8 endpoints; endpoint registers at base + 0xc00,
  CTR_TX/CTR_RX = 0x80/0x8000 (STM32 USBFS EPnR layout).
- Event handlers `FUN_080203da` / `FUN_08020428` run a per-endpoint state byte
  (states 2–8): reset → `FUN_08020000`, SETUP → `FUN_0802009e` (SET_ADDRESS via
  `FUN_0802039e`, SET_CONFIGURATION via `FUN_0801fd6a`), IN → TX engine.
- TX engine `FUN_08020466` pulls packet chunks through a per-endpoint data-source
  callback at +0x18 (remaining at +0x10, max at +0x14). BTABLE count encoding in
  `FUN_08020b40` (BL_SIZE bit 0x8000 for lengths ≥ 0x3f); PMA copies
  `FUN_0802075c` / `FUN_08020344`.
- Open: which registered callback produces the 0x67 heartbeat — needs the
  registration site or an endpoint-attributed live capture.

## Follow-up 2 (same session): twin descriptor handlers (EV-072)

- `FUN_08020194` and `FUN_080315e8` are identical GET_STATUS/GET_DESCRIPTOR
  handlers over two separate class instances (descriptor-table pointers at
  class+0x1c device / +0x20 config / +0x24 string, class request handler at
  +0x18). This explains why USB string and descriptor tables appear TWICE in the
  image (0x678f2… and 0x6dc32…): two compiled USB personality instances, not a
  data duplicate.
- No direct `+0x18 = FUN_…` stores exist in the decompiled output: TX callbacks
  are installed indirectly (config table or class-struct chain). Heartbeat
  attribution therefore needs a deeper data-flow pass or an endpoint-attributed
  live capture; further quick static passes have hit diminishing returns.


## Follow-up 3 (same session): part-4 peripherals, hash absence, boot flow (EV-099/100)

- Literal-pool scan of the ARM slice: USB 51, GPIOB 29, TIM4 21, GPIOD 17, DMA1 17,
  TIM1 15, USART1 15, UART4 14, SPI2 13, SCB 11, RCC 8, WWDG 4; no ADC constants.
  Part 4 owns USB, the panel serial links and TIM1/TIM4; TIM1-as-motor-PWM inferred.
- No MD5/CRC32/SHA-256 constants in the ARM slice: with EV-094, the base update path
  shows no cryptographic integrity check on either side (simple sums not excluded).
- Boot mode entry (device side): dispatcher 0xa0 payload sets +0x20, snapshots tick to
  +0x5c, sets +0x24 = 3, delays 500 ms — consistent with the Tuner's wait for PID 7078.
  Power-on entry still unverified.
- Skipped range [0x42000,0x48000): 24,576-byte pedals-family build (reset 0x08010305,
  SP 0x20006458, 63.5% byte-equal to the shipped pedals image), present in PC/Xbox and
  PS5 base files alike — corroborates EV-097.

## Reproduce

```sh
"$G/support/analyzeHeadless.bat" generated/firmware-decompile-base-arm/project arm \
  -process pc-slice.bin -readOnly -noanalysis \
  -scriptPath tools/native-analysis -postScript ExportRace.java \
  generated/firmware-decompile-base-arm
# then owner-map grep over generated/firmware-decompile-base-arm/pseudocode.c
```
