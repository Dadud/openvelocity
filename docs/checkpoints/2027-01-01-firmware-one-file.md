# Firmware checkpoint — one file with everything

Date: 2027-01-01 · Branch: `claude/project-thread-fp5up5` · Author: Claude, for the owner

- Changed: main program 0.1.2, where a swing with no hands is damped first and the force halved only if that isn't enough (EV-357). One package with our main and panel
  programs and our screen design ([what is in it](../firmware-package.md)). The install tool takes it. A writer for the screen, in simulation only.
- EV-356: the Tuner's Part Two writes four screen files, not two, so it can put back whatever our pictures might land on.
- Verified: all scenarios on the final build (one fails on purpose, six stay inconclusive, as before), the install rehearsed stock, ours, stock and with a power cut, seven drives,
  and the test suite on GitHub. The screen writer on a simple model with cuts, lost answers, leftovers and a smaller memory. All 92 blocks also went
  through stock's own main program in simulation: the same bytes arrived, and nothing was written anywhere else
- Open: nothing of 0.1.2 has been on a wheel. Writing a real screen needs decision 0013 and a recorded Part Two.
