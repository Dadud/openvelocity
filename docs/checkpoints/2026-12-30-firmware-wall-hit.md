# Firmware: wall hit in the simulated motor chip

The owner's shut-offs come with a heavy force and then a sudden high one, such as a wall in
BeamNG (EV-189). `motor_bench` now covers that too.

- More force the same way is mild: a 17% step from 60%.
- Force the other way is the hardest hit: about 151% of full in one step, on both 1.9.2 and the
  older unlabeled build. A 50 ms ramp cuts that to about 46% (EV-190).

Assumed: that the wall turns the force round, and the limits in the
[kerb checkpoint](2026-12-30-firmware-motor-bench.md). The motor and the supply are not modelled,
so this does not show why the wheel switches off.
