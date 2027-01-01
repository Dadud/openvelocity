# Our own program for every chip

Asked for by the owner on 2027-01-01 ([decision 0014](decisions/0014-every-chip-ours.md)). **Simulation only**, and nothing is installed until all are done.

| Chip | Our program | What is left before it could go on a wheel |
|---|---|---|
| Main | 0.1.2, started on the wheel as 0.1.0 (EV-347) | See USB work there (EV-348) |
| Control panel | Written, matches stock in simulation | Never ran on a real panel |
| Radio | [Written](firmware/own-radio.md), matches stock in simulation (EV-359) | The radio driver has to work on a real chip once. Pairing a new rim |
| Rim | Not written. Same family of chip, and the same radio driver covers it. Buttons, paddles, dials, lights and the message are known (EV-244, EV-253) | USB with its update command; how its loader starts it; the lights' exact timing |
| Pedals | Not written. Message, converter and start-up are known (EV-261, EV-262) | Calibration, its USB report, the load cell's numbers. Stock rewrites its own loader at start; ours must never |
| Motor | Not written. What it does is known (EV-234, EV-241, EV-242), and stock's own runs on the virtual wheel to compare with | The [safety gate](safety.md#path-out-of-these-prohibitions-roadmap-gates): a separate power cutoff and emergency stop, sensor and overheating checks, a test fixture, and a review by someone qualified. Current scaling and motor constants are unmeasured |

Order: radio first, because nobody knew whether it could be done. Then the rim, which shares its driver, then the pedals, then the motor.
**The motor decides when everything can be installed**, because software alone can't meet its gate.

The shifter and F1-style rim are separate devices and not part of this.
