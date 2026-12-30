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

## Reproduce

```sh
"$G/support/analyzeHeadless.bat" generated/firmware-decompile-base-arm/project arm \
  -process pc-slice.bin -readOnly -noanalysis \
  -scriptPath tools/native-analysis -postScript ExportRace.java \
  generated/firmware-decompile-base-arm
# then owner-map grep over generated/firmware-decompile-base-arm/pseudocode.c
```
