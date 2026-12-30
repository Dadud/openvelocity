# How the stock Tuner updates the wheel (static analysis)

Read from the Tuner's code (EV-093, EV-094). **OpenVelocity sends none of this.** Nothing here
has been seen on the wire or tested.

1. Download the shifter and base images.
2. Send the shifter image.
3. Ask the wheel to restart in boot mode — raw `67 64`, gated by the device-side
   update flag (EV-109) — then wait for USB product 7078 (7093 on PS5).
4. Cut the base file into four parts and, for each one, send the raw 3-byte
   erase `01 <tag> 00`, then numbered blocks `01 <tag> 38 <offset LE16 = 56*index
   & 0xFFFF> <data>` (EV-110).
5. Send the finish packet `01 <tag> 00` — the same bytes as erase; the device
   commits only when the block set is complete (EV-110, model decision for the
   partial case).

| Part | Base file range | Tag | What it is | Basis |
|---|---|---|---|---|
| 1 | `0x00000`–`0x2c000` | `0xc0` | Bluetooth radio (RISC-V CH58x) | EV-008; very likely the link to the rim (EV-098) |
| 2 | `0x2c000`–`0x39000` | `0xa0` | **Motor controller. Off limits.** | Inferred (EV-095) |
| 3 | `0x39000`–`0x42000` | `0xb0` | Control panel: buttons, toggles, dials, probably lights | Inferred (EV-096) |
| 4 | `0x48000`–end | `0x80` | USB and main program | EV-064 |

Bytes `0x42000`–`0x48000` hold a pedals-family image that this sequence never sends (EV-097).
The rim, pedals and display have their own update paths.

## Which part to change first

Part 3 is the best first candidate. It is small, separate from the motor controller, and
reads the panel switches, so it probably sees the power and K-Drive buttons. Whether it can be
updated by itself is unknown. The menus are drawn by the display, and the program that
switches between them is most likely part 4; the rim's SELECT, D-pad and E2 arrive from the
rim. So the power button idea points at part 3 (and part 4 to report it), and the SELECT and
D-pad latch at part 4.

## What this means for custom firmware

- The app adds no signature or checksum in this sequence. That does **not** show the wheel
  accepts a changed image: it may check the image itself.
- The app doesn't read a reply per block, so it can't notice a lost block. Our updater has to
  be tested against that in a simulator first.
- A wheel in boot mode shows up as product 7078. Whether it can always get back there after a
  failed update is unknown, and is the main recovery question.

## Next, offline — answered 2026-12-30 (EV-099, EV-100)

1. **Which part runs the menus and panel buttons:** part 3 (EV-096). Part 4 (ARM,
   EV-071) additionally drives the panel link itself: its literal pools hold USART1
   (15 refs) and UART4 (14 refs) alongside USB (51), TIM4 (21), TIM1 (15), SPI2 (13)
   and DMA1 (17), with WWDG present and no ADC constants. TIM1 is the STM32
   advanced motor-control timer — consistent with part 4 also gating motor outputs;
   reading that as motor control is inferred, not established.
2. **Image check in the parts:** no MD5, CRC32 or SHA-256 constants exist in ANY
   flashed image — parts 1-4, the skipped range and the rim (EV-104, superseding
   the ARM-slice-only EV-100) — and the app sends none (EV-094). Standard-hash
   integrity checks are absent from everything shipped; whether the wheel checks
   images at all, by other means, in its boot ROM or outside the flashed images,
   remains unknown (device-side authentication: open).
3. **Boot mode entry (identified, EV-109):** the host command is `67 64` after
   an unlock call (EV-101); the device handler is FUN_080212b8, which requires
   the unlock flag, then erases application pages and system-resets (AIRCR)
   into the on-chip updater state machine (FUN_080106d4). Power-on entry into
   boot mode remains unverified.

Also confirmed this session: the skipped range [0x42000,0x48000) is a 24,576-byte
pedals-family build (same reset vector 0x08010305, SP 0x20006458 vs the shipped
pedals' 0x20006460; 63.5% byte-equal), carried in both the PC/Xbox and PS5 base
files but never flashed by this flow — an independent corroboration of EV-097.
