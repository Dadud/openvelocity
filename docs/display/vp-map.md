# Display / VP map and menu paths (W7)

Offline catalogues only (`dgus_catalog`, `dgus_pages`, `dgus_bindings`).

## Show-file inventory (PC/Xbox `14ShowFile.bin` + `22_Config.bin`)

- 59 pages, 1,250 controls, **524 distinct control VPs** spanning 0x0000–0x2200.
- Control types: variable icon 1,123; text 80; numeric data 43; slider 2;
  image animation 1; icon rotation 1.
- 18 text-default rows in the initialization region (plus nonzero words,
  trailing bytes, SP initializers).
- Icon/binding side (earlier passes): 16_bg 429 entries, 23_icon 1,335 entries;
  1,094 icon references → 1,047 complete / 46 sparse / 1 empty slot.

## Who writes those VPs

- Host → wheel: the **report 0x24** frame is the DGUS bridge — the host sends
  raw `5a a5 …` frames and the base forwards them to the display
  (EV-102; `docs/protocol/tuner-report-layouts.md`).
- The ARM's `FUN_08012568` (128 call sites / 53 constant 7-bit addresses) is a
  **register writer for a companion device**, not the DGUS VP path (EV-125) —
  it was the earlier VP-map candidate and is now ruled out for that role.
- The DGUS display runs its own screen logic (kernel on the panel); the base
  only supplies VP values. The panel's executable/kernel is not in the archive.

## Menu paths — what is and is not known

The main program picks the page itself, with register 0x0084 (EV-171, EV-172). Read from its code
and the show file, not yet watched on the screen:

| Page | Screen | Value | Step and range |
|---|---|---|---|
| 7 | Dash | see below | |
| 8 | Menu | | |
| 10 | Profile | name 0x1335, icon 0x1336 (208 + number) | |
| 16 | Rotation | 0x1355 | 10, 90–2600 |
| 26 | Brightness | 0x1386 | 1, 0–10 |
| 49 | Smoothing | 0x1467 | 1, 0–100 |
| 50 | Force strength | 0x1468 | 1, 0–100 |
| 51 | Center spring | 0x1469 | 1, 0–100 |
| 53 | Damping | 0x146A | 1, 0–100 |

Dash: profile text 0x1004, last control icon 0x1301, strength text 0x1305, force mode text 0x1307,
rotation 0x130B and 0x130C (one 32-bit number, EV-247), firmware text 0x130D, steering dot 0x1311 (pictures 2101–2192), clutch, brake,
throttle and fourth bar 0x1312–0x1315 (pictures 62–161).

- The 0x24 bridge frames the Tuner sends for UI uploads (`WriteUIPiece`,
  `WriteUIBlock`, `WriteUIComplete` in EV-128) are documented in
  `docs/protocol/tuner-report-layouts.md`.

## Open

- The remaining pages; the RMD's own kernel
  (absent from the archive).

## Our own look

`tools/dashboard/build_skin.py` draws pages 7, 10, 16, 26, 49, 50, 51 and 53 anew and packs them with our own pictures (EV-355). They read the same
variables as the stock pages, so they'd show the right values with stock's main program too. Added use: the ten lights 0x1035 to 0x103E
show how hard the game pushes (EV-354). How the files would get into the screen: [decision 0013](../decisions/0013-screen-write.md).
