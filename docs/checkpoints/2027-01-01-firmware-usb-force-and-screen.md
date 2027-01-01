# Firmware checkpoint — USB fix, truer force, and a look of our own

Date: 2027-01-01 · Branch: `claude/project-thread-fp5up5` · Author: Claude, for the owner

- On the real wheel: our 0.1.0 started without USB (EV-347), stock was put back (EV-349). Cause found, and 0.1.1 fixes it in simulation (EV-348).
- Force: effects stock's motor program plays wrong are corrected, both gains count (EV-351), a tenth of a millisecond less delay, which nobody will feel (EV-353), a swing with no hands is damped (EV-352).
- Dash: the ten lights show how hard the game pushes (EV-354).
- Screen: our own pages, drawn and packed (EV-350, EV-355). Writing them is [decision 0013](../decisions/0013-screen-write.md), proposed.
- Verified: the whole test suite, run in parts, with the private files where a test asks for them, and the same on GitHub without them. Five tests first failed on my own changes
  or on a rounding mistake in the simulated cable; each was fixed at its cause and run again. Scenarios on the final build: all pass but "noise on the motor link", which fails
  on purpose, and six that stay inconclusive. 22 drives against stock: 18 within 2%, four different on purpose
  ([guide](../install-guide.md#the-build)). Install rehearsed stock, ours, stock, and with a power cut: stock at the end both times
- Open: everything above on the real wheel. The motor, supply and car numbers in the simulation are guesses, so how it feels is for the owner to judge.
  The shut-offs are not solved. The smoothing setting does nothing we can measure.
