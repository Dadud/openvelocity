# Decision 0007 — One settings format for the wheel, USB and the app

Date: 2026-12-30 · Status: accepted

## Context

The open main firmware needs settings that can be changed on the wheel's own screen and from the
companion app, and that survive power-off. Two formats would drift apart.

## Decision

The same 44 bytes are used in memory, in flash and in USB feature report `0x4F`. The firmware
defines them in `openfw/main/settings.h`, the package in `openvelocity.settings`. Numbers are
little-endian.

| Byte | Meaning | Allowed |
|---|---|---|
| 0 | Version | 1 |
| 1 | Active profile | 0–3 |
| 2 | Screen brightness, percent | 10–100 |
| 3 | Zero | 0 |
| 4–11 | The control for each menu job: open, previous, next, less, more, dial less, dial more, back | 0 (none) to 24, no control twice |
| 12–43 | Four profiles of 8 bytes: rotation in degrees (2 bytes), force, spring, damper, smoothing, two zeros | 90–2600, then 0–100 each |

Controls 1–16 are the rim's button bits, 17–20 the D-pad (up, right, down, left), 21 and 22 the
second dial left and right, 23 and 24 the first dial.

- The wheel checks every value and refuses the whole report if one is wrong. The package applies
  the same rules first, and a test compares the two.
- A change works at once and is saved two seconds after the last one.
- Any change to the layout gets a new version number.

## Saving

Two flash pages, `0x0803E000` and `0x0803E800`, hold a log of 64-byte records with a number and
a CRC-32. The newest good record counts, so losing power while saving loses that save at most.
No reference to these pages was found in stock's main program, and stock's own settings aren't touched. A
page that has data we didn't write is never erased; then settings simply aren't saved. The same
happens if power is lost during an erase and leaves odd data behind.

## Consequences

- The app can be written and tested against the simulated wheel without touching stock's protocol.
- This report exists only in our firmware. It must never be sent to a wheel that runs stock, so
  the app has to recognise our firmware before it writes.
- Decision 0003 and Gate 2 still govern writes to a stock wheel.
