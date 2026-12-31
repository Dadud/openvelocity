# 2026-12-31: firmware, updates on the virtual wheel

- **Branch:** `claude/project-thread-fp5up5`
- **Author:** claude-agent

Offline work only. Nothing was sent to a wheel.

## Findings

- EV-206: our recovery check could restart for ever if the loader leaves its tick on. Fixed.
- EV-207: updates and power cuts on the whole virtual wheel, for eight combinations of guesses about the missing loader code.

## Changed

- `vwheel/core.py`: interrupts, priorities, two stacks and sleep. More timers, pin edges and transfer interrupts in `f103.py`.
- `vwheel/loader.py`: a stand-in for the base loader, and a computer that updates the way the stock Tuner does.
- `openfw/common/start.c`: interrupts off in the first instruction. Both programs grew by four bytes.

## Verified

- Interrupts against `tests/programs/interrupts.c`, a program made by the compiler, with expected values from its settings.
- The bug with a test that fails without the fix.

## Open

- Stock programs on the virtual wheel (B-01) need the owner's private files.
- Ruling loader guesses out with the stock programs (B-02).
