# How the stock Tuner updates the wheel (static analysis)

Read from the Tuner's code (EV-093, EV-094). **OpenVelocity sends none of this.** Nothing here
has been seen on the wire or tested.

1. Download the shifter and base images.
2. Send the shifter image.
3. Ask the wheel to restart in boot mode, then wait for USB product 7078 (7093 on PS5).
4. Cut the base file into four parts and, for each one, erase and then send it in numbered
   56-byte blocks.
5. Send one finish message.

| Part | Base file range | Target tag |
|---|---|---|
| 1 | `0x00000`–`0x2c000` | `0xc0` |
| 2 | `0x2c000`–`0x39000` | `0xa0` |
| 3 | `0x39000`–`0x42000` | `0xb0` |
| 4 | `0x48000`–end | `0x80` |

Part 4 is the ARM image with the USB descriptors (EV-064). The rim, pedals and display have
their own update paths.

## What this means for custom firmware

- The app adds no signature or checksum in this sequence. That does **not** show the wheel
  accepts a changed image: it may check the image itself.
- The app doesn't read a reply per block, so it can't notice a lost block. Our updater has to
  be tested against that in a simulator first.
- A wheel in boot mode shows up as product 7078. Whether it can always get back there after a
  failed update is unknown, and is the main recovery question.

## Next, offline

1. Work out which part runs the menus and the panel buttons.
2. Look for an image check in the parts, and for how boot mode is entered at power-on.
