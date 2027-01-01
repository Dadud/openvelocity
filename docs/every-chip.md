# Our own program for every chip

Asked for by the owner on 2027-01-01 ([decision 0014](decisions/0014-every-chip-ours.md)). **Simulation only**, and nothing is installed until all are done.
**All six are written**, and run together in simulation as one wheel (EV-372).

| Chip | Our program | What is left before it could go on a wheel |
|---|---|---|
| Main | **Boots on the real wheel** (0.1.0, EV-347). 0.1.3 is the current build | See USB work on the wheel (EV-348) |
| Control panel | Written, matches stock in simulation | Never ran on a real panel |
| Radio | [Written](firmware/own-radio.md), matches stock in simulation (EV-359) | The radio driver has to work on a real chip once. Pairing a new rim |
| Rim | [Written](firmware/own-rim.md), matches stock in simulation (EV-362), and works there with our radio (EV-363) | **A way in.** The Tuner has a drawing of a USB-C socket at its back (EV-375), which the owner hasn't seen yet ([open](firmware/rim.md#usb)). Without it the rim would have to be opened. Then the same radio driver, whether its loader starts ours, and pairing |
| Pedals | [Written](firmware/own-pedals.md), matches stock in simulation (EV-367). Stock's own loader installs it and puts stock back there (EV-368) | A first start on a real chip. The way in is their own USB plug (EV-370) |
| Motor | [Written](firmware/own-motor.md), gives stock's force in simulation (EV-371), and lets go when something fails (EV-373) | The [safety gate](safety.md#path-out-of-these-prohibitions-roadmap-gates): a separate power cutoff and emergency stop, sensor and overheating checks, a test fixture, and a review by someone qualified. Current scaling and motor constants are unmeasured |

Order: radio first, because nobody knew whether it could be done. Then the rim, which shares its driver, then the pedals, then the motor.
**The motor decides when everything can be installed**, because software alone can't meet its gate.

The shifter and F1-style rim are separate devices and not part of this.
