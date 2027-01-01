# Our own radio program

**Changed.** The owner decided that nothing is installed until every chip runs our program ([decision 0014](../decisions/0014-every-chip-ours.md)).
The radio came first, because nobody knew whether it could be done. It is written (`openfw/radio/`), with a model of the radio registers
(`vwheel/air.py`) and runs beside stock's (`vwheel/radio_runs.py`). The simulated chip's ports 2 and 3 had the wrong interrupt numbers, which the
comparison showed: stock's program hung there after a message on port 2.

**Verified, in simulation.** `own-radio`, `own-radio-rim`, `own-radio-compare`, `stock-radio` and `stock-rim` pass. `tests/test_own_radio.py`: six planted
mistakes are caught, noise doesn't stop it, and its watchdog brings it back (EV-358 to EV-361).

**Written from.** The protocol facts on the radio page, and the public iSLER project for the radio itself. While reading stock's program, two interrupt
routines of the maker's closed library and its set-up calls were looked at too. Nothing from them is in our code.

**Open.** It has never run on a chip ([what no simulation can settle](../firmware/own-radio.md#what-no-simulation-can-settle)). Pairing, the phone app
and accessory updates are left out. `openfw/check.py` reads Arm code only. Next: the rim program (B-24).
