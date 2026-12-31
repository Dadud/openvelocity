# 2026-12-30: firmware, the update path re-read and the first patch

- **Branch:** `main`
- **Author:** claude-agent

Offline work only. Nothing was sent to a wheel.

## Findings

- EV-147: the "gate arming" path from EV-111 is the factory reset.
- EV-148, EV-149: corrected update packets. Erase is tag+1, blocks carry a plain number, and
  one finish packet ends the whole update. Replaces EV-110.
- EV-150: entering update mode erases part of the main program. `FUN_080106d4` is the normal
  main loop, not an updater (corrects EV-109).
- EV-151, EV-152: most of the base loader, and all of the pedals loader, are in the shipped
  files. The pedals loader checks nothing before starting a program.
- EV-153, EV-154: hook points for SELECT and the D-pad. The power button was not found.
- EV-155: the SELECT latch works in simulation.

## Changed

- `updater_sim` rebuilt with the corrected packets. Our plans can only name the panel and the
  main chip, always rewrite the main chip last, and refuse a package that changes any chip
  they don't write.
- New `fwpatch`, `thumb_sim` and `tools/firmware-patch/`.
- `docs/firmware/` is tracked; the ignore rule for vendor files was hiding it.

## Verified

- 258 tests pass, including the stock code before and after the patch on a private image.
- Patched file differs from stock in the 218 declared bytes only.

## Open

- Does the base loader check images, answer every block, and stay put after an interruption?
  Does holding Menu and View at power-on enter it? All need a spare wheel.
- Where the power button is read.
- The latch has no on-screen sign yet.
