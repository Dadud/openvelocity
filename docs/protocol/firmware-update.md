# How the stock Tuner updates the wheel (static analysis)

Read from the Tuner's code and the firmware images. **OpenVelocity sends none of this.**
Nothing here has been seen on the wire or tested. "Inferred" marks what we concluded from a
related image instead of reading it in the base's own code.

## The sequence

1. Download the shifter and base images, and send the shifter image.
2. Send `67 64`. The main program leaves a note for the loader and restarts. In PC mode it
   erases nothing; in console mode it first **erases the end of itself** (EV-164, corrects EV-150).
3. Wait up to a minute for USB product 7078 (7093 on PS5).
4. For each part, in the order radio, motor, panel, main:
   - erase: `01 <tag+1> 00`, then wait 3.5 seconds;
   - blocks: 64 bytes, `01 <tag> 38 <block number LE16> <56 data bytes>`, padded with `ff`.
5. Finish once, after the last part: `01 83 00`. The wheel restarts.

(EV-148, EV-149. This replaces the byte patterns in EV-110, which had one shared packet for
erase and finish, and a wrapped byte offset in place of the block number.)

| Part | Base file range | Tag | What it is | Basis |
|---|---|---|---|---|
| 1 | `0x00000`–`0x2c000` | `0xc0` | Bluetooth radio (RISC-V CH58x) | EV-008; very likely the link to the rim (EV-098) |
| 2 | `0x2c000`–`0x39000` | `0xa0` | **Motor controller. Never flashed; design only** | Inferred (EV-095, EV-158) |
| 3 | `0x39000`–`0x42000` | `0xb0` | Control panel: buttons, toggles, dials, probably lights | Inferred (EV-096) |
| 4 | `0x48000`–end | `0x80` | USB and main program | EV-064 |

Bytes `0x42000`–`0x48000` hold a pedals-family image that this sequence never sends (EV-097).
The loader also knows a fifth tag, `0xd0`, that the Tuner never uses (EV-148).
The rim, pedals and display have their own update paths.

## What this means for custom firmware

- **Parts are erased and written separately.** An update that never names the motor
  controller looks possible (inferred). Our update model refuses its tags in two places.
- **Plan to rewrite the main program every time**, even for a panel-only change. Console mode
  damages it in step 2. PC mode doesn't, but nobody has seen what the loader does next, so
  don't count on a harmless trip into update mode.
- **The loader probably checks nothing.** The complete loader in the pedals image has no
  checksum or signature, and starts any program whose first word isn't blank (EV-152). The
  base loader is the same family, but the part of it that decides is missing from our files.
- **A lost block goes unnoticed** unless the sender waits for replies. The Tuner doesn't. Our
  model stops before "finish" when a reply is missing. Whether the base loader replies to
  every packet still has to be seen on a wheel.

## The loader

An old copy of most of the base loader sits unused after the main program in the shipped
files: `0x080015f8`–`0x08009f44` in the PS5 file, a shorter piece in the PC file (EV-151).
The first 5.6 KB is missing. It holds the packet handler and the decision to stay in the
loader or start the program (EV-176).

**Where to look for the rest:** the main program is laid over this copy, so older files can show
more. We checked seven, back to 1.4.6 and PS5 0.11 (EV-178). The best adds 64 bytes, the end of the
loader's start-up routine (EV-179). A file older than 1.4.6 might show more; otherwise the rest has
to be read from a chip.

- The pedals loader stays put until an update finishes, so an interrupted update can be
  repeated. The base loader probably does the same (inferred).
- The base loader reads the Menu and View buttons at start-up, which suggests a
  hold-to-recover combination (inferred, never tried).

Both need a spare wheel to confirm. See [recovery](../hardware-recovery.md).

## Which part to change first

The main program (part 4). It gets rewritten in any update, and the SELECT latch lives there.
A first patch is built and tested in simulation: [firmware patches](../../tools/firmware-patch/README.md).
We have not found the power button in the main or panel program (EV-154), so changing what it does
needs more work.
