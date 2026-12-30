# How the stock Tuner updates the wheel (static analysis)

Read from the Tuner's code (EV-093, EV-094). **OpenVelocity sends none of this.** Nothing here
has been seen on the wire or tested.

1. Download the shifter and base images.
2. Send the shifter image.
3. Ask the wheel to restart in boot mode, then wait for USB product 7078 (7093 on PS5).
4. Cut the base file into four parts and, for each one, erase and then send it in numbered
   56-byte blocks.
5. Send one finish message.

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

## Next, offline

1. Match part 3's 18 inputs to the panel's controls, and find how it reports them to part 4.
2. Find where part 4 handles SELECT, BACK, the D-pad and E2 for the menus.
3. Look for an image check in the parts, and for how boot mode is entered at power-on.
