# One file with everything

The [app](using-the-tools.md#the-app-with-our-firmware) installs its main program, and its pedals program on the pedals' own USB plug. The rest stays in the file for now ([decision 0016](decisions/0016-test-release-and-the-app.md)).

`openvelocity-0.1.5.ovfw` holds all we make for the wheel. It is an ordinary zip with a list that names each part's place, size and SHA-256.
2,977,579 bytes, SHA-256 `93ff6591d39597c0f848d447005e0dc7d5f4bfefddab28202ac9dd97d88baf92`. (0.1.4 was `a9d5cbec`. The last 0.1.3 file is `8cf7dbf7`. Earlier 0.1.3 files, `92ef726c`, `58e29a92` and `eeec44c3`, have the same main
program and older ones for the panel, the first two also for the rim and the first for the pedals.)

```powershell
python -m openvelocity.package generated\openvelocity-0.1.5.ovfw --archive D:\Projects\velocityone-firmware   # only looks
```

| Part | Goes to | State |
|---|---|---|
| `main.bin` | Main chip | Can be installed with the [install guide](install-guide.md), with the owner's yes each time. 0.1.3 runs on the owner's wheel (EV-378), 0.1.5 hasn't been there yet |
| `screen-pictures.icl` | Screen, slots 48 to 59 | Can be written from the app while stock runs, rehearsed in simulation (EV-398, [decision 0013](decisions/0013-screen-write.md)). Never on a real screen |
| `screen-pages.json` | Screen, inside the owner's own page file | As the pictures |
| `panel.bin` | Panel chip | Can be installed from the app, together with the main program (EV-385). Never run on a real panel. The wheel also works with stock's (EV-199) |
| `pedals.bin` | Pedals | Can be installed from the app, rehearsed with the maker's own loader (EV-382). Never run on real pedals |
| `radio.bin` | Radio chip | Can be installed from the app, rehearsed in simulation (EV-391). The real wheel refused it twice when started from our program; now it starts from stock, untried (EV-397). Never run on a real chip |
| `rim.bin` | Rim | In simulation only. Nothing installs it yet |
| `motor.bin` | Motor chip | **Locked.** In simulation only, and no tool can send it, until the [safety gate](safety.md#path-out-of-these-prohibitions-roadmap-gates) is met |

**Not in it:** the maker's own screen pages. Our pages are put into the owner's copy on the owner's computer.

**Is it all ours?** Yes. Compared with the stock files in runs of 12 bytes or more, what matches is the list of force effects our program gives Windows, which
follows the USB standard as stock's does, the fixed fields of the screen's page format, and patterns any JPEG picture has. The longest run in the main
program is 38 bytes, inside that list.

Two writes, not one: the main chip and the screen have different ways in. **The screen has to be written first, while the wheel runs stock.**

To build it: `python openfw/build.py generated/openfw`, then `python tools/make_package.py generated/openfw generated/openvelocity-0.1.5.ovfw`. The
programs come out the same every time. The pictures also depend on the version of Pillow.
