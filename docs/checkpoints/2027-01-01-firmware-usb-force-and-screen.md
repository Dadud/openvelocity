# Firmware checkpoint — USB fix, truer force, and a look of our own

Date: 2027-01-01 · Branch: `claude/project-thread-fp5up5` · Author: Claude, for the owner

- On the real wheel: our 0.1.0 started without USB (EV-347), stock was put back (EV-349). Cause found, and 0.1.1 fixes it in simulation (EV-348).
- Force: effects stock's motor program plays wrong are corrected, both gains count (EV-351), a tenth of a millisecond less delay, which nobody will feel (EV-353), a swing with no hands is damped (EV-352).
- Dash: the ten lights show how hard the game pushes (EV-354).
- Screen: our own pages, drawn and packed (EV-350, EV-355). Writing them is [decision 0013](../decisions/0013-screen-write.md), proposed.
- Verified: @@VERIFIED@@
- Open: everything above on the real wheel. The motor, supply and car numbers in the simulation are guesses, so how it feels is for the owner to judge.
  The shut-offs are not solved. The smoothing setting does nothing we can measure.
