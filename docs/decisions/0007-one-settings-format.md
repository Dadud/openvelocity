# Decision 0007 — One settings format for the wheel, USB and the app

Date: 2026-12-30 · Status: accepted

## Context

The open main firmware needs settings that can be changed on the wheel's own screen and from the
companion app, and that survive power-off. Two formats would drift apart.

## Decision

The same 112 bytes are used in memory, in flash and in USB feature report `0x4F`. The firmware
defines them in `openfw/main/settings.h`, the package in `openvelocity.settings`. Numbers are
little-endian. This is version 2, from 2026-12-31. Version 1 had 44 bytes and never ran on a wheel, so
nothing converts it.

| Byte | Meaning | Allowed |
|---|---|---|
| 0 | Version | 2 |
| 1 | Active profile | 0–3 |
| 2 | Screen brightness, percent | 10–100 |
| 3 | A tap on the power button | A job; 0 is how stock works |
| 4–30 | Three ways to open the screen: long press, double press, toggle switch. 9 bytes each: the control that opens it, then the controls for previous, next, less, more, dial less, dial more, accept, back | Opener 0 means unused. Buttons for the first two, 25–29 for the toggle. No control twice in one way, nor one opener for both presses |
| 31 | Zero | 0 |
| 32–63 | Four profiles of 8 bytes: rotation in degrees (2 bytes), force, spring, damper, smoothing, force detail (1: in proportion to the game, since 0.1.5), a zero | 90–2600, 0–100 each, 0–1 |
| 64–111 | 16 binds of 3 bytes: control, job of a press, job of a long press | No control twice. Unused ones are all 0 |

**Controls.** 1–16 are the rim's button bits: A, B, X, Y, LT, RT, BACK, SELECT, gear down, gear up, RS1
right and left, RS2 right and left, LSB, RSB. 17–20 are the D-pad (up, right, down, left), 21 and 22 E2
left and right, 23 and 24 E1. 25–29 are T1 to T5, 30–33 B1 to B4, 34–37 View, Menu, Share and GUIDE.
The panel's dials D1 to D3 have no number yet.

**Jobs.** 0 nothing, 1–124 a game button, 129–134 volume up, volume down, mute, play or pause, next and
previous track. 255 is the control's usual job, only for a press next to a long press. 192–239 are
kept for macros. Everything else is refused.

**Rules.** Only buttons can have a long press, and not the ones that open the screen, which wait
already. The toggle that opens the screen can't have a bind. Nothing on the screen is bound to a toggle.

- The wheel checks every value and refuses the whole report if one is wrong. The package applies
  the same rules first, and a test compares the two.
- A change works at once and is saved two seconds after the last one.
- Any change to the layout gets a new version number.

## Saving

Two flash pages, `0x0803E000` and `0x0803E800`, hold a log of 128-byte records with a number and
a CRC-32. The newest good record counts, so losing power while saving loses that save at most.
No reference to these pages was found in stock's main program, and stock's own settings aren't touched. A
page that has data we didn't write is never erased; then settings simply aren't saved. The same
happens if power is lost during an erase and leaves odd data behind.

## Consequences

- The app can be written and tested against the simulated wheel without touching stock's protocol.
- This report exists only in our firmware. It must never be sent to a wheel that runs stock, so
  the app has to recognise our firmware before it writes ([decision 0009](0009-recognising-our-firmware.md)).
- Decision 0003 and Gate 2 still govern writes to a stock wheel.
