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

- Unknown: which VPs encode page numbers / menu state, and how the on-wheel
  (rim) menu navigation maps to VP writes. The WP-level mapping (page index ↔
  VP value ranges, touch-page VPs) needs the per-page VP dump joined against
  observed screen behaviour — the catalogue side is ready (see above), the
  observation side is owner-gated.
- The 0x24 bridge frames the Tuner sends for UI uploads (`WriteUIPiece`,
  `WriteUIBlock`, `WriteUIComplete` in EV-128) are documented in
  `docs/protocol/tuner-report-layouts.md`.

## Open

- Page ↔ VP semantic table; on-wheel menu state machine; the RMD's own kernel
  (absent from the archive).
