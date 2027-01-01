# 2026-12-31: firmware, the install tool with the real stock programs

- **Branch:** `claude/project-thread-fp5up5`
- **Author:** claude-agent

This finishes B-20. Simulation only. Nothing was sent to a wheel, and the stock files stay outside git.

## Findings

- EV-230: stock goes into update mode when the tool asks, and the tool installs ours and puts stock back, also with power cuts.
- EV-231: with a loader that never answers, the tool stops with clear advice, and stock goes back on the Tuner's way.
- EV-232: **the chip model had two faults** that only stock ran into. Stock's saves were dropped and its waits ended at once.

## Changed

- `vwheel/f103.py`: the flash's lock bit, and the counter's flag.
- `vwheel/install.py`: starts from the real stock programs, `--silent`, and the version read over USB.
- `installer.py`: advice of its own for a wheel that never answered.

## Open

- Does the real loader answer? Only a wheel, or the missing loader part, can tell.
- How long the real power button has to be held to switch on. It would show which clock the loader leaves (EV-232).
