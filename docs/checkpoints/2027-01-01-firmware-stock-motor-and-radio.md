# 2027-01-01: firmware, stock's motor and radio programs run, and the list before the first flash

- **Branch:** `claude/project-thread-fp5up5`
- **Author:** claude-agent

The owner asked to close the gaps between simulation and wheel, and for one list of what is still unknown before the first flash.
Simulation only. Nothing was sent to a wheel, and the stock files stay outside git.

## Findings

- EV-234: stock's motor program runs unchanged between our two programs and a simulated motor. Small and middle forces are up to
  1.7 times stronger than our stand-in gave.
- EV-235: **the motor keeps its force while an update starts.** Our program now clears it first.
- EV-236, EV-237: a trip to ours and back leaves other saved data alone; our programs also start from stock's fast clock.
- EV-240: stock's radio program runs too, and our main program gets from it what it got from the stand-in.
- EV-238, EV-239: the position sensor's pin and framing corrected, and the motor chip checked against its public datasheet.

## Changed

- `vwheel/n32.py`: the motor chip, its sensor, and stock's program in the stand-in's place. `physics.ThreePhase`: a three-phase motor.
- `riscv_sim.py` and `vwheel/ch58.py`: the radio chip. The maker's closed library is answered by a stand-in.
- `vwheel/core.py`, `blocks.py`, `thumb_sim.py`: float registers, and more instructions translated.
- `openfw/main`: clears all effects before it asks for the loader.
- [First flash](../first-flash.md): the list.

## Verified

- `python -m pytest` without the private files: 674 passed, 46 skipped.
- `stock-motor` and `stock-radio` with the private file: PASS.
- The RISC-V interpreter against Unicorn, over 10,000 random instructions.
- `python openfw/check.py generated/openfw`: both programs ok.

## Open

- The stand-in still has its straight strength curve, so the supply results (EV-227) are too mild (B-04).
- The rim, pedals and display are stand-ins.
