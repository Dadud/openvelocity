# Build path and flash layout (W2)

Static analysis plus a local toolchain install; no device access.

## Toolchain

- `arm-none-eabi-gcc 16.2.0` is available in MSYS2 UCRT64 (`pacman` package
  `mingw-w64-ucrt-x86_64-arm-none-eabi-gcc` + binutils + newlib).
- Invocation gotcha: calling the `.exe` directly from Git Bash exits 1 with no
  message (DLL path). Use `MSYSTEM=UCRT64 /c/msys64/usr/bin/bash -lc 'cd <dir>
  && arm-none-eabi-gcc ...'`.
- Smoke build: a freestanding Thumb C file (`-mcpu=cortex-m3 -mthumb -Os -c`)
  produces a valid ELF object (reset stub + vector entry). So an assembler-level
  patch path is usable today.
- No compiler identification strings (GCC / ARMCC / clang) exist in any of the
  five ARM images; the vendor compiler flags are unknown, so a **byte-identical
  stock rebuild is not reachable offline** from the binaries alone. The
  practical path is binary patching (or a from-scratch replacement project),
  not recompiling stock.

## Memory maps (from vector tables and image bytes)

| Image | Load base | Size (B) | Initial SP | Reset vector | Plausible vectors | Free space (largest 0xFF run) | 0xFF share |
|---|---|---|---|---|---|---|---|
| Base part 4 (ARM, main/USB) | 0x08010000 | 156,184 | 0x2000f720 | 0x08022c69 | 63 | 644 B at 0x08035f94 | 1.7% |
| Base part 2 (motor) | **0x08006000** | 53,248 | 0x200057b8 | 0x080061b1 | 88 | 4 B — effectively full | 1.0% |
| Base part 3 (panel/VCU) | 0x08010000 | 36,864 | 0x20004d50 | 0x08011069 | 63 | **9,308 B at 0x08016ba4** | 26.4% |
| Pedals | 0x08010000 | 64,100 | 0x20006460 | 0x08010305 | 63 | **17,004 B at 0x08015d94** | 27.3% |
| Shifter | 0x08010000 | 39,428 | 0x200051d0 | 0x080147d1 | 63 | 2 B — effectively full | 1.4% |

Notes:
- Part 2 is linked at **0x08006000**, not 0x08010000: its Ghidra import base is
  0x08006000 (headless log). EV-119's part-2 pool-to-function mapping used
  0x08010000 and is wrong for part 2; its peripheral word counts stand (pool
  values are absolute) but function owners for part 2 remain unmapped.
- Flash erase geometry: part 4's updater erase loop steps 0x800 (2 KB) pages
  (EV-109). Page size for the other images is not yet confirmed.
- Free space: part 3 (~9 KB at 0x08016ba4) and the pedals image (~17 KB at
  0x08015d94) have useful blank regions for patch space; part 4 and the
  shifter do not (part 4's 644 B is marginal). Part 4 also carries about 23 KB of
  unused loader copy after its own code ends at 0x080303f4 (EV-151), which a larger
  patch could replace. 0x08030000 up to 0x08037000 is erased on
  the way into update mode from console mode only (EV-164), and rewritten by the update.
- The standalone pedals/shifter/rim images are separate USB devices (PIDs in
  EV-119's Tuner scan) — their update path is via the Tuner's per-device
  managers, not the base's four-tag session.

## RISC-V images (part 1 CH58x radio, rim CH32V20x)

- Toolchain: not installed here; the public `ch32fun` + `minichlink` (MIT) is
  the candidate build/flash path (docs/related-work.md). Assessment only in
  W2; build attempt is future work.

## Patching

`openvelocity.fwpatch` applies a declared patch to the exact stock file and proves nothing
else changed. `openvelocity.thumb_sim` runs the result offline. The first patch is the
[SELECT latch](../tools/firmware-patch/README.md).

## Next steps (W2 continuation candidates)

- Confirm part-2 pool→function mapping using base 0x08006000.
- Recover the ISR stub map for part 3's TIM vectors (Capstone) to find which
  timer drives the sample/queue/drain chain.
- RISC-V toolchain smoke test (riscv-none-elf-gcc or ch32fun).
