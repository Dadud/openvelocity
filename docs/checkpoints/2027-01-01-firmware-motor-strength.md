# Motor stand-in against stock, the rim's program, and a dial bug

**Changed.** `parts.MotorChip` follows what stock's motor program did in the same place: limit, curve, smoothing, soft start, weak
forces, springs, drag (EV-241, EV-242). `motor_bench` counts 0.1 ms ticks. `physics_runs` uses the same curve and timing (EV-243).
Scenarios wait out the 2 s of a third of the force before they measure.

**Checked.** Each effect was played to both, on copies of one simulated wheel. `stock-motor` passes, and now also asks that both give the
same force within 1% of the limit. The numbers in `tests/test_vwheel.py` are stock's. `stock-force` passes.

**Found on the way.** The times in EV-186, EV-187 and EV-190 were ten times too long, and the limit is 7600, not 6000.

**Open.** A sine wave of 100 ms comes out 15% stronger than stock's. Lowering the rotation made stock give a third of the force again for
about 2 s; the stand-in doesn't. Dead bands and the gentle end stop were not compared. Everything here is simulation.

## The rim's own program

**Changed.** `vwheel/ch32.py` runs the rim's private file beside stock's radio program; `stock-rim` checks every button, the D-pad, the
paddles and a dial, through to the computer (EV-244). `controls.c` takes one click per dial movement (EV-245).

**Checked.** `stock-rim` passes with the new main program: 19 of 19 game controls, one key press for each dial movement of 1, 2 or 4
counts. The build before the fix fails the same run, with 5 to 14 presses.

**Open.** Stock's larger step when a dial turns fast is not copied. Counts per click of the real dial are unknown. The screen stays
a stand-in: no file we have holds its own program.
