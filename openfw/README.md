# Open firmware

Firmware for the VelocityOne Race written from scratch, under the project's MIT licence. No
vendor code. **An early main program has started on the owner's wheel, without USB (EV-347); the rest has only run in simulation.** Nothing in this folder can flash a wheel.
See [the plan](../docs/open-firmware-plan.md).

| Folder | Chip | State |
|---|---|---|
| `panel/` | Control panel: buttons, three dials, 18 lights | Complete in simulation |
| `radio/` | Radio: collects rim, pedals and panel, and the link to the rim ([page](../docs/firmware/own-radio.md)) | Matches stock in simulation. `check.py` doesn't read RISC-V code yet |
| `rim/` | The standard rim: buttons, dials, color lights, its end of the radio link ([page](../docs/firmware/own-rim.md)) | Matches stock in simulation |
| `air/` | The radio driver base and rim share | |
| `pedals/` | The pedals: three readings, curves, settings, their own USB ([page](../docs/firmware/own-pedals.md)) | Matches stock in simulation |
| `motor/` | The motor chip: current control, forces, end stop, finding the center ([page](../docs/firmware/own-motor.md)). **Simulation only** | Gives stock's force in simulation |
| `plug/` | The small USB device the rim and pedals programs share | |
| `main/` | Main chip: USB, links to the other chips, power | Controls, binds, force feedback, end stops, menus and saved settings work in simulation |
| `common/` | Start-up code both use | |

Build it with `python openfw/build.py generated/openfw`. It needs `arm-none-eabi-gcc`.

`tests/test_panel_firmware.py`, `test_main_firmware.py`, `test_main_force.py`,
`test_main_menu.py`, `test_controls.py` and `test_main_monkey.py` run the compiled programs on simulated boards. With a private copy of the stock firmware they also run the stock routines on
the same inputs and compare the results. The simulation doesn't cover electrical timing, the real clock, or the serial line itself.

## Differences from the stock panel program

- Contact bounce no longer shows up as extra presses, and a press still registers right away.
- Runs at the chip family's documented 72 MHz. Stock runs it at about 216 MHz.
- Light commands with a wrong checksum are ignored, as in stock. Lights are refreshed ten times
  a second.
- The lights are green for the first second, so that a person can see whose program runs (EV-385).
- Stock's USB and debug text output are left out. We found no use for them in the wheel.

## Differences from the stock main program

- PCs only. It leaves the console authentication chip alone, so an Xbox won't accept it.
- **Force needs a live computer.** When USB goes away or sleeps, effects are dropped and every
  strength is sent as 0. Only the end stops stay.
- Strengths only rise by 1% every 20 ms, after connecting, waking up or a changed setting. They
  drop at once.
- Strengths start at stock's lowest setting, 25%. A new rotation limit pushes gently for three seconds.
- One flat menu of seven settings instead of stock's menu tree, on the screens the panel already has.
  A long press on SELECT latches screen mode: the D-pad and second dial move, A keeps a change, B
  undoes it or leaves. The game doesn't see those controls meanwhile. A double press or a toggle switch
  can open it too, each with its own controls.
- A short press of SELECT reaches the game when it is let go, because the wheel waits to see how long it gets.
- 16 button binds: a game button, a spare one or a media key, with an optional second job for a long
  press. Media keys are a separate USB device to the computer, so games don't see them.
- Four profiles, saved in flash pages where we found no stock data. See
  [the format](../docs/decisions/0007-one-settings-format.md).
- When a game sends updates faster than the motor chip takes them, only the newest value goes out.
  Stock keeps one waiting message, so a second one replaces it even if it was a different command.
- Four stock force bugs are avoided; see [part 4](../docs/firmware/part4-main.md#force-reports).
- The base's own buttons register at once. Stock needs them held for 20 ms.
- **The power button works like stock**: button 36 after a quarter of a second, off after 3 seconds (EV-226). A tap can be given a job.
- The second rim dial, which stock keeps for its menus, is buttons 38 and 39 while the menu is closed.
- Controls let go half a second after a device goes quiet, as in stock.
- Four ways back to the loader: the update command, View and Menu held at power-on, three
  starts in a row that each last under ten seconds, or a damaged program. It checks itself at every start.
- It tells the app what it is, in [a report of its own](../docs/decisions/0009-recognising-our-firmware.md).
- Its USB number, `1209:0001`, is reserved for private testing. **It must not be released with it.**

[What every program here must always do](RULES.md), rule by rule, with the tests that hold each one. `check.py` reads
the compiled programs and fails if one could write the loader, the option bytes or an unlisted register, or run out of
stack. `tests/monkey.py` uses the simulated wheel at random ([how we work](../docs/methods.md)).
