# One file with everything

**On hold:** nothing is installed until every chip runs our program ([decision 0014](decisions/0014-every-chip-ours.md)). Radio, rim, pedals and motor aren't in this file.

`openvelocity-0.1.2.ovfw` holds all we make for the wheel. It is an ordinary zip with a list that names each part's place, size and SHA-256.
2,944,347 bytes, SHA-256 `4f31af5fa01bc2390f022b85f9651b991c32c9ef5799c5486f259196b8fc70d2`.

```powershell
python -m openvelocity.package generated\openvelocity-0.1.2.ovfw --archive D:\Projects\velocityone-firmware   # only looks
```

| Part | Goes to | State |
|---|---|---|
| `main.bin` | Main chip | Can be installed with the [install guide](install-guide.md), with the owner's yes each time. 0.1.2 has not run on a wheel yet |
| `screen-pictures.icl` | Screen, slots 48 to 59 | Ready and rehearsed in simulation. No tool for a real screen yet ([decision 0013](decisions/0013-screen-write.md)) |
| `screen-pages.json` | Screen, inside the owner's own page file | As the pictures |
| `panel.bin` | Panel chip | In simulation only. The wheel works with stock's panel program, so it isn't needed (EV-199) |

**Not in it:** programs for the motor, radio, rim and pedals. Three of them are [written](every-chip.md) but have only run in simulation, and our main program is made to work with stock's. The maker's own screen
pages aren't either: our pages are put into the owner's copy on the owner's computer.

**Is it all ours?** Yes. Compared with the stock files in runs of 12 bytes or more, what matches is the list of force effects our program gives Windows, which
follows the USB standard as stock's does, the fixed fields of the screen's page format, and patterns any JPEG picture has. The longest run in the main
program is 38 bytes, inside that list.

Two writes, not one: the main chip and the screen have different ways in. **The screen has to be written first, while the wheel runs stock.**

To build it: `python openfw/build.py generated/openfw`, then `python tools/make_package.py generated/openfw generated/openvelocity-0.1.2.ovfw`. The main and
panel programs come out the same every time. The pictures also depend on the version of Pillow.
