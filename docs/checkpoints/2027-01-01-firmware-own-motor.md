# Our own motor program

**Changed.** The motor chip has a program of ours (`openfw/motor/`), for simulation only. `vwheel/motor_runs.py` runs it alone, in trouble, beside stock's, and in a wheel where all six chips
run our programs. `check.py` reads it too, now follows floating-point code, and refuses any write into the loader or any function that has no business at the power stage.

**Verified, in simulation.** `own-motor`, `own-motor-trouble`, `own-wheel` and `own-motor-compare` pass (EV-371 to EV-373). `tests/test_own_motor.py`: eight kinds of trouble, the first start,
a new center, and eight planted mistakes that are caught.

**Found.** The original burns off extra voltage from about 48 V, not 24 V, and above 45 V it only sets a flag. The motor model had both wrong; corrected, and the wall-hit results came out the same.
The full comparison caught a mistake of ours: every moment of too high a voltage counted for ever, so a few violent hand movements switched the motor off for good.
The interpreter lacked the instructions that widen and add in one step; they are in, and checked against the other emulator.

**Written from.** The motor page, and what stock's program does when run. No code is copied.

**Open.** It must not run on a wheel: the safety gate needs a power cutoff, a test fixture and a review by someone qualified. Not done: the whole range of possible motors, recorded drives, a frozen sensor.
Next: the rim's colors and switch-off from our main program (B-26).
