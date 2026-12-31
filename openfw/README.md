# Open firmware

Firmware for the VelocityOne Race written from scratch, under the project's MIT licence. No
vendor code. **None of it has run on a wheel, and nothing here can flash one.**
See [the plan](../docs/open-firmware-plan.md).

| Folder | Chip | State |
|---|---|---|
| `panel/` | Control panel: buttons, three dials, 18 lights | Complete in simulation |

Build it with `python openfw/build.py generated/openfw`. It needs `arm-none-eabi-gcc`.

`tests/test_panel_firmware.py` runs the compiled program on a simulated board. With a private
copy of the stock firmware it also runs the stock routine on the same pins and compares the
reports. The simulation doesn't cover electrical timing, the real clock, or the serial line itself.

## Differences from the stock panel program

- Contact bounce no longer shows up as extra presses, and a press still registers right away.
- Runs at the chip family's documented 72 MHz. Stock runs it at about 216 MHz.
- Light commands with a wrong checksum are ignored, as in stock. Lights are refreshed ten times
  a second.
- Stock's USB and debug text output are left out. We found no use for them in the wheel.

Rule for every program here: the command that returns to the loader (`36 02 03`) always works.
