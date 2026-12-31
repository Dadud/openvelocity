# Open firmware

Firmware for the VelocityOne Race written from scratch, under the project's MIT licence. No
vendor code. **None of it has run on a wheel, and nothing here can flash one.**
See [the plan](../docs/open-firmware-plan.md).

| Folder | Chip | State |
|---|---|---|
| `panel/` | Control panel: buttons, three dials, 18 lights | Complete in simulation |
| `main/` | Main chip: USB, links to the other chips, power | Controls work in simulation. No force feedback, menus or display yet |
| `common/` | Start-up code both use | |

Build it with `python openfw/build.py generated/openfw`. It needs `arm-none-eabi-gcc`.

`tests/test_panel_firmware.py` and `tests/test_main_firmware.py` run the compiled programs on
simulated boards. With a private copy of the stock firmware they also run the stock routines on
the same inputs and compare the reports. The simulation doesn't cover electrical timing, the real clock, or the serial line itself.

## Differences from the stock panel program

- Contact bounce no longer shows up as extra presses, and a press still registers right away.
- Runs at the chip family's documented 72 MHz. Stock runs it at about 216 MHz.
- Light commands with a wrong checksum are ignored, as in stock. Lights are refreshed ten times
  a second.
- Stock's USB and debug text output are left out. We found no use for them in the wheel.

## Differences from the stock main program

- PCs only. It leaves the console authentication chip alone, so an Xbox won't accept it.
- **It never asks for force**, end stops included. That comes next.
- The base's own buttons register at once. Stock needs them held for 200 ms.
- Hold power for two seconds to switch off. A short press is button 36, free to bind in games.
- The second rim dial, which stock keeps for its menus, is buttons 38 and 39.
- Controls let go half a second after a device goes quiet. Stock waits five seconds.
- Three ways back to the loader: the update command, View and Menu held at power-on, or three
  starts in a row that each last under ten seconds.
- Its USB number, `1209:0001`, is reserved for private testing. **It must not be released with it.**

Rule for every program here: the way back to the loader always works.
