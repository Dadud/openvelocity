# Firmware: kerb hit in the simulated motor chip

**Question.** The owner and others report the wheel switching off under strong force. Does the
relax-when-still feature in 1.9.2 make hard hits sharper, and would a short force ramp help?

**Done.** `thumb_sim` now runs single-precision instructions. `motor_bench` starts a stock motor
program, sends it settings and game reports in stock's own formats, and records the force it asks
for. Tests need the private archive and are skipped without it.

**Result (EV-184 to EV-188).**

- The feature is not the cause. Both builds jump to 84% of full force in one step; 1.9.2 starts
  from 0 where the older build starts from 1.3%.
- Force is refreshed every 10 ms. Ramps of 10, 20 and 50 ms cut the largest jump to about 60%,
  55% and 27%. The peak stays the same.
- Force also shrinks with an analog reading that is probably a temperature.
- The older build gives no force at exactly half force. 1.9.2 does.

**Limits.** This is what the program asks for. The motor, the supply and its trip point are not
modelled. Assumed: a cool wheel, full strength, smoothing 50, wheel held still at the center. The
different current-loop settings between 1.5.6 and 1.9.2 (EV-182) are untested here.

**Next.** Compare the current loop with 1.5.6 settings, then add a motor model with labelled
assumptions.
