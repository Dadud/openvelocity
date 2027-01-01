# STATUS

The current state of the project in one page. Read this first, then
[`docs/code-map.md`](code-map.md) to find the code for your area.

This file is a snapshot, not a log. Change it only when the current state changes (a gate
moves, a blocker clears, the priorities change, or the verified counts below go up). The
history of each piece of work goes in its own file under [`docs/checkpoints/`](checkpoints/),
so parallel branches don't edit the same lines.

## Where things stand

| | |
|---|---|
| Goal | [Mission and milestones](../ROADMAP.md); the release is the approved [v1 target](v1-target.md) |
| Stock programs | Every function [listed](firmware/functions/README.md), read in outline; the radio maker's library is not read |
| Our firmware | Main and panel programs written from scratch; both run in simulation. Main 0.1.3 runs on the owner's wheel and Windows sees it and its buttons (EV-378, EV-379); 0.1.0 had no USB (EV-347, EV-348). A [test release](release.md) for the owner's wheel installs the main, panel, radio and pedals programs ([decision 0016](decisions/0016-test-release-and-the-app.md)); a public one waits for every chip ([decision 0014](decisions/0014-every-chip-ours.md)). **All six programs are written** and run together in simulation (EV-372). The motor's is [for simulation only](firmware/own-motor.md) until its [safety gate](safety.md) is met ([state](every-chip.md)) |
| Virtual wheel | Both programs run together with timed links, USB, motor and supply ([how faithful](simulation/fidelity.md)). Updates run in it too, with a stand-in loader. All four of stock's programs in the base run on it too, the motor and radio ones each next to ours (EV-224, EV-225, EV-234, EV-240) |
| Companion app | Reads a real wheel on Windows. Changes our firmware's settings and opens the install tool, and has done the second on the owner's wheel (EV-378), also as a Windows program (EV-387). Shows what force a game asks for (EV-388). Changing settings is so far seen in simulation only (EV-377) |
| Install and return | Simulated for each guess about the loader (EV-195, EV-198, EV-207), and from and to the real stock programs (EV-230). The connection for a real wheel is built and rehearsed the same way (EV-331), and has worked on the owner's wheel each time (EV-344, EV-346, EV-347, EV-349) |
| Gate 1 | Open. Passive Tuner recording by the owner ([capture plan](protocol/capture-plan.md)) |
| Gate 2 | Open. Decision 0003 (the rules for settings writes) is accepted, and settings of our own firmware are its first entry (decision 0016). A stock wheel still waits for a recording, and every kind of write for the owner's yes |
| Hardware posture | Read-only, but for the first install under [decision 0012](decisions/0012-first-install.md): the owner runs it, with a yes for each step. Stock, stock with one changed figure and our 0.1.0 were written on 2027-01-01. **The wheel runs our 0.1.3 now** (EV-378, [safety](safety.md)) |
| Last verified | All 854 tests pass on GitHub, which skips those that need the private archive; evidence register up to EV-391 |
| Full history | [Checkpoint index](checkpoints/README.md) |

## Open blockers

These block a first flash, not offline work. The full list is in [first flash](first-flash.md).

- **The part of the base loader that decides what starts is missing** from all our files (EV-176). So we don't
  know what happens after an update is cut off, or whether it checks more than that a program is there: it took stock with one byte changed (EV-346) and ours (EV-347). Holding View while plugging in opens
  update mode, with stock (EV-324) and with ours (EV-349). Not tried with a program that doesn't start.
- **No spare wheel, and none is coming** ([decision 0010](decisions/0010-no-spare-wheel.md)), so no repair of a broken wheel has been
  tried. The read-only backup is on hold for lack of a debug probe ([plan](backup-plan.md)).
- **Motor numbers are guesses**, and of the supply only the rating is known, so the shut-offs under strong force can't be explained yet.

## Next priorities

Only the [v1 target](v1-target.md) is worked on until it is out, one item at a time (owner, 2026-12-31). The power
button check is done (EV-329). Step 1 of the [install guide](install-guide.md) is done (EV-340). So is step 2, stock over stock with our tool (EV-344), and step 2b, stock with one changed figure: the wheel takes a changed program (EV-346). Step 3 was tried with 0.1.0 and stock put back. Next is the owner's test of 0.1.3 with the app ([decision 0016](decisions/0016-test-release-and-the-app.md)). Backlog items without a **v1** mark wait.
