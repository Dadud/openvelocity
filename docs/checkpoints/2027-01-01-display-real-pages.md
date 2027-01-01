# The wheel's own pages, drawn

**Changed.** `vwheel/screen.py` draws the screen's pages from the owner's private page and picture files, with the values our program
writes. That showed a bug: the dash reads rotation as 32 bits and we filled one half. Fixed in `menu.c` and `display.c` (EV-247).

**Checked.** Dash, menu, profile, rotation, brightness, smoothing, strength, spring and damping pages, looked at one by one. The
maker's start file holds 1000 as 32 bits in the same place. `tests/test_vwheel_screen.py` uses made-up pages.

Also searched every stock file for a check on code. None found; the loader's first 5.6 KB is missing (EV-246).

**Open.** The screen's program and font are in no file. Four small icons are missing from the Tuner's pictures. "ROAD" is lit on the
dash because the start file says so; our program has no such modes.
