# Variants — W5

## PS5 vs PC/Xbox (byte comparison of the archived payloads)

| Pair | Result |
|---|---|
| Pedals | **byte-identical** (64,100 B, 0 differing bytes) |
| Config (`22_Config.bin`) | 131,076 B, 335 bytes differ in 38 runs (small tweaks) |
| Show file (`14ShowFile.bin`) | 51,584 vs 56,416 B, shares only prefix 9 / suffix 35 bytes |
| Shifter | 39,428 (PC) vs 29,336 (PS5): no shared prefix/suffix (separate builds) |
| Rim | 51,172 vs 51,224: shares 3-byte prefix / 46-byte suffix |
| Base | same size 451,096; 341,514 bytes differ (75.7%); 7,319 runs; block-level check: 30.1% of PS5 16-byte blocks also appear in the PC file, first match at offset 0 (vector table identical) |

Reading: PS5 builds are separate builds of the same project (shared headers and
some code), not patches on the PC image; the base differs wholesale but keeps the
same memory layout (identical header/vector table). Pedals need no variant.

## Embedded pedals-family image in the base file

- The base file's skipped range [0x42000, 0x48000) (24,576 B) starts with
  SP 0x20006458 and reset 0x08010305 — the same reset vector as the standalone
  pedals image (SP differs by 8). 15,592/24,576 bytes (63%) match the standalone
  pedals image's head, so it is a pedals-family build embedded in the base file.
- Role unknown (candidate: the pedals image the base carries for a from-base
  update path, or a bootloader payload). Recorded as open.

## KD3

- Out of scope: KD3 images belong to a different product and are not analysed.

## Open

- Decompile the embedded 24 KB image and diff its functions against the pedals
  image; identify what differs in the PS5 base (given only ~30% shared blocks,
  a function-boundary diff would be heavy — defer).
