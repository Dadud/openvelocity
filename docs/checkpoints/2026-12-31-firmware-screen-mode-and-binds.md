# 2026-12-31: firmware, screen mode, button binds and the power button

- **Branch:** `main`
- **Author:** claude-agent

Offline work only. Nothing was sent to a wheel.

## Findings

- EV-192: stock lets go of button 36 half a second after the power button is released.
- EV-193: what the new parts do on the simulated wheel.

## Changed

- `openfw/main/controls.c` decides what each control does: its usual job, a bind, or the screen.
- Screen mode latches on a long press of SELECT. A double press or a toggle switch can open it too.
  A keeps a change, B undoes it or leaves.
- 16 binds with a press and an optional long press. Media keys are their own USB device.
- The power button has stock's timing. The 2-second switch-off, the force cut and the tap that reached
  games are gone, as the owner asked.
- [Settings format 2](../decisions/0007-one-settings-format.md), 112 bytes, and a settings page for all of it.
- [The v1 target](../v1-target.md) is approved. The plan for a first flash that reads the wheel's memory
  was dropped from it.

## Verified

- 19 tests in `test_controls.py`, plus changed menu, force, USB and app tests.
- 12 bugs planted on purpose: 10 are caught, three of them only after tightening the tests. The other
  two make no practical difference.
- The settings page was used in a browser against the simulated wheel, at desktop and phone width.

## Open

- **None of this has run on a wheel or a real computer.** Whether Windows takes media keys and buttons
  above 100 from the wheel needs a check on hardware.
- D1 to D3 can't be bound yet: how their turns map to clicks isn't known well enough.
- The app still can't write to a real wheel. Recognising our firmware and decision 0003 come first.
- Owner: the two-minute power button check.
