# Wheel test list for the companion

OpenVelocity only listens in every step and has no way to write to the wheel. Close games
first and keep hands off the rim.

**Done on Windows (2026-12-30):** `info`, `doctor`, `monitor`, steering, pedals, paddles, most
buttons, the panel dials and the K-Drive button. Results are in the
[report layouts](../protocol/tuner-report-layouts.md#confirmed-on-hardware).

**Left, not urgent** (the owner has no Linux PC, so a contributor could do the first):

| Do this | Expect | Undo |
|---|---|---|
| On a Linux PC: follow the README's Linux section, then run `info`, `doctor`, `monitor` | The same results as on Windows | Delete the udev rule file |
| Optional, with the shifter attached: run `monitor` and move through the gears | `GEAR_1` and so on | Return to neutral |

Don't hold the K-Drive button: that turns the wheel off.
