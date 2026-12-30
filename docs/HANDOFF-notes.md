# Handoff notes — corrections and status vs. the private archive HANDOFF.md

Source: `D:/Projects/velocityone-firmware/HANDOFF.md` (2026-12-29). This file tracks what
OpenVelocity verified, what moved, and what remains open when using that handoff as input.

## Verified (now reproducible)

- Archive integrity: 37/37 payload hashes re-verified (`openvelocity manifest verify`).
- Component decode results (JAL targets, ARM vector values, entropy, DGUS signature) —
  see `docs/firmware-map.md`; these were hand-computed for the handoff and are now
  tool-reproducible.
- PS5 pedals byte-identical to PC pedals (handoff asserted by size; now hash-verified).

## Refined vs. handoff

- Base PC vs PS5 differ starting at offset 108 (handoff only said "different bytes").
- 14ShowFile.bin: handoff said "DWIN DGUS-II content"; still true, but the simple
  length-prefixed record structure was rejected — real grammar is unresolved (EV-022).
- Handoff's "Wheel (rim) 1.02" naming follows Tuner app progress strings
  ("Downloading Race Wheel Firmware" vs "Downloading System Firmware"); the payload→
  physical-board mapping remains inferred until protocol capture.

## Still open from the handoff (unchanged)

- HID transaction protocol, report IDs, component routing, flash-mode entry.
- Installed firmware versions on the physical wheel (displayable in Tuner; not queried by us).
- Device-side authentication/rollback checks.
- Bootloader regions: likely absent from CDN images (Cortex-M app bases 0x08010000/
  0x08014000 imply resident bootloaders we do not possess).
