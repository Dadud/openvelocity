# Our own rim program

**Changed.** The standard rim's chip has a program of ours (`openfw/rim/`). The radio driver moved to `openfw/air/` and serves both ends of the link. The
simulated rim chip learned its radio registers (`vwheel/air.py`, `RimAir`), USB, the page for the loader's mark, its tick and its watchdog.

**Verified, in simulation.** `own-rim`, `own-rim-plug` and `own-rim-compare` pass (EV-362 to EV-364), and so do the radio's runs after the move.
`tests/test_own_rim.py`: ten planted mistakes are caught. With our four programs the whole wheel runs without any code of the maker's but the motor's stand-in.

**Found.** Stock's rim loses one count when a dial goes back across its starting place (EV-365). The rim page had byte 2 of the message wrong, and a button
combination for the loader that no button reaches. Our main program never sends the rim a color or "switch off" (B-26).

**Written from.** The rim page, WCH's public register descriptions and the iSLER project. Stock's code was read for facts: pins, timings, message bytes, which
registers are set to what. None of it is copied.

**Open.** It has never run on a chip, and the rim's loader isn't in any file we have ([what no simulation can settle](../firmware/own-rim.md#what-no-simulation-can-settle)).
Next: the pedals (B-25).
