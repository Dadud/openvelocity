# Our own program for every chip

Asked for by the owner on 2027-01-01 ([decision 0014](decisions/0014-every-chip-ours.md)). **Simulation only**, and nothing is installed until all are done.
**All six are written**, and run together in simulation as one wheel (EV-372).

| Chip | Our program | What is left before it could go on a wheel |
|---|---|---|
| Main | **Runs on the real wheel, and Windows sees it** (0.1.3, EV-378) | Controls, menus and force seen there |
| Control panel | Written, matches stock in simulation | Never ran on a real panel. It can be installed from the app, with our main program (EV-385) |
| Radio | [Written](firmware/own-radio.md), matches stock in simulation (EV-359) | Can be installed from the app in simulation (EV-391). The real wheel refused it twice, before anything was written (EV-397). It now starts from stock, untried. The radio driver has to work on a real chip once. Pairing a new rim |
| Rim | [Written](firmware/own-rim.md), matches stock in simulation (EV-362), and works there with our radio (EV-363) | **Its loader.** The rim has a USB socket (EV-380), so it needn't be opened, but its loader is in no file we have: the Tuner's messages for it are known (EV-381), but not what it answers, or whether it starts ours ([rim](firmware/rim.md#usb)). Then the same radio driver, and pairing |
| Pedals | [Written](firmware/own-pedals.md), matches stock in simulation (EV-367). Stock's own loader installs it and puts stock back there (EV-368), with the app's tool (EV-382) | A first start on a real chip, by the owner from the app, over their own USB plug (EV-370) |
| Motor | [Written](firmware/own-motor.md), gives stock's force in simulation (EV-371), and lets go when something fails (EV-373) | The [safety gate](safety.md#path-out-of-these-prohibitions-roadmap-gates): a separate power cutoff and emergency stop, sensor and overheating checks, a test fixture, and a review by someone qualified. Current scaling and motor constants are unmeasured |

Order: radio first, because nobody knew whether it could be done. Then the rim, which shares its driver, then the pedals, then the motor.
**The motor decides when everything can be installed**, because software alone can't meet its gate.

The shifter and F1-style rim are separate devices and not part of this.
