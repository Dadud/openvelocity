# 2026-12-31: firmware, stock runs on the virtual wheel

- **Branch:** `claude/project-thread-fp5up5`
- **Author:** claude-agent

This finishes B-01, the owner's acceptance test. Simulation only. Nothing was sent to a wheel, and the stock files stay
outside git.

## Findings

- EV-222: the adapter is rated 24 V, 5 A. EV-227: with that, fewer possible wheels switch off in a wall hit.
- EV-223: the main and panel chips are likely Air32F103 or MH32F103.
- EV-224: stock's main and panel programs start, reach the computer, and give the same buttons and forces as ours.
- EV-225: a simulated update puts all of stock back over our programs, byte for byte, and stock starts.
- EV-226: **we had read the main program's times ten times too long.**
- EV-229: our main program works with stock's panel program left alone, the planned first install.
- EV-228: one public note about an older version. Files of older versions are public too (EV-320).

## Changed

- `vwheel/clone.py`, `rtc.py`, `i2c.py`, `sound.py`: the parts stock needs and ours doesn't.
- `vwheel/stock_runs.py`: five scenarios that need the private file, and say BLOCKED without it.
- `openfw/main`: the power button now follows stock's real times, 0.25 s and 3 s.
- The install tool's advice and the loader stand-in: **hold View while plugging in USB**, not Menu and View, as the owner's
  wheel showed (EV-324). With a damaged main program it stays a guess (A-23).

## Verified

- `python -m pytest` without the private files, in parts: 587 passed, 39 skipped. With the files, the tests that need
  them passed too, including the five stock scenarios.
- `python openfw/check.py generated/openfw`: both programs ok.
- The noise test rested on luck: other seeds passed it by chance. It now sends 200 messages instead of 40, and six
  seeds out of six show the weakness (EV-204).

## Open

- The motor, radio, rim, display, headphone and console chips are stand-ins.
- Nothing was compared with a real wheel's timing.
- Kept on purpose: our gentle end stop lasts 20 s, and stock's 2 s. (The gap between motor messages was 4 ms here; see EV-233.)
- What turns on stock's gentle end stop.
