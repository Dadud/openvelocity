# 2027-01-01: what stands between us and a release

**Decided:** the owner keeps waiting for all six chips, so the [release page](../release.md) now names two blockers.

**Changed**
- Rim: the Tuner has a drawing of a USB-C socket at the back of the rim (EV-375). That reopens EV-366. The pages that said "no socket" now say it is open.
- Motor: [what the review needs](../motor-review.md), item by item, with an order for the tests and when to stop.
- New run: the motor program stops by itself. The watchdog ends it after 0.2 s (EV-376). Nobody had run that before.

**Verified:** `own-motor-trouble` and the new case in `test_own_motor.py` pass in simulation; `test_docs.py` passes.

**Open:** the owner looks behind the rim's lower-left knob. What the rim's loader does stays unknown, since it is in no file we have.
