# Checkpoint — 2026-12-30 — W2 build path and flash layout

Workstream W2 of docs/research-plan.md. Static plus a local toolchain install.

## Implemented

- docs/firmware-build.md: toolchain status, per-image memory maps, free space,
  page-size note, patch-strategy conclusion; EV-121, EV-122.
- MSYS2 arm-none-eabi toolchain installed and smoke-tested (Thumb object).

## Verified

- Bases: p4 0x08010000, p2 0x08006000 (correction EV-122), p3 0x08010000,
  pedals 0x08010000, shift 0x08010000 — SP/reset/vector counts recorded.
- Free space: p3 9,308 B at 0x08016ba4; pedals 17,004 B at 0x08015d94; p4 only
  644 B; p2 and shift nearly full.
- No GCC/ARMCC/clang strings in the images: vendor toolchain/flags unknown,
  byte-identical stock rebuild not reachable offline; patch/from-scratch path.
- arm-none-eabi-gcc 16.2.0 works from MSYS2 UCRT64 login shell.

## Open

- RISC-V toolchain (ch32fun) not installed/attempted this pass.
- Page sizes for p2/p3/pedals/shift unconfirmed; part 2 pool→function mapping to
  redo at its correct base.

## Next

- W3: main ARM (part 4) remaining semantics.
