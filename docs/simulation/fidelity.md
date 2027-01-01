# How close the simulation is to the wheel

**It shows what programs do on a model. It never shows that a real wheel is safe.** The model's assumptions
are A-01 to A-38 in [assumptions](../assumptions.md).

## The virtual wheel, part by part

`python -m openvelocity.vwheel` runs these together on one clock. The same seed gives the same run.

| Part | How it is modelled | Missing | Trust |
|---|---|---|---|
| Our main and panel programs | The compiled programs, instruction by instruction. The interpreter is checked against another emulator (EV-201) | | High |
| Main and panel chips | From ST's public manual: clock start, clock gating, serial, DMA, flash and its delays, watchdog, converter, USB. Unknown registers stop the run | Exact instruction time, faults inside interrupts, clone-only registers, bus conflicts. The real chip may be a clone (A-01) | Medium |
| Serial lines | Every byte takes its time; wrong speed, noise, loss and delay | Electrical levels | High for timing |
| Computer | USB requests, polling, repeats, sleep and unplugging | Windows and Linux drivers, bus errors | Medium |
| Motor chip | **A stand-in** from documented messages | The stock program itself, its filters, faults and own end stop | Low for force, medium for messages |
| Radio and rim | **A stand-in** that sends the 55-byte frame | Everything else; sender and trigger are read from the radio program (EV-250), the times are inferred (A-06) | Low |
| Display | **A stand-in** for the commands we use | Drawing, touch, timing | Medium for commands |
| Motor, supply, heat | Textbook equations over ranges | Real numbers. Almost all are guesses (A-10) | **None for a verdict**: results are never better than INCONCLUSIVE |
| Loader | A stand-in that takes the Tuner's packets over the simulated USB cable and writes flash at the chip's speed, with a switch for each guess (`vwheel/loader.py`, EV-207) | The deciding 5.6 KB, the links that carry blocks to the other chips, how long it takes to appear | Low: per guess |
| Stock main and panel programs | Not in the virtual wheel yet. Single routines run in older tests | Whole images: B-01 in the [backlog](../backlog.md) | |

**Force has separate levels**, kept apart in the plant: what the game sends, torque asked for, current target,
current, torque at the magnets, movement. `motor_bench` stops at the second.

## The biggest gaps, in order

1. The stock programs don't run as a whole, so the model has no reference but our reading of them.
2. The motor chip is a stand-in.
3. No motor or supply number was measured.
4. The loader's decision is unknown.
5. Radio and rim are stand-ins with guessed timing.

## What it has shown so far

| Finding | Evidence |
|---|---|
| Both programs start together, reach a computer and the display, and miss no millisecond, even at 2.5 clocks per instruction | EV-202 |
| If our main program hangs under force, the force can stay until the watchdog acts: 0.2 s, up to 0.27 s with a slow watchdog clock (it was 1.6 s) | EV-203, EV-213 |
| Noise can change a force unnoticed, because stock's message has no check sum | EV-204 |
| In 22 drives our programs miss no millisecond. A game that freezes leaves its last force on, and a frozen or jumped position goes unnoticed | EV-217, EV-218 |
| A wall hit at full strength switches off some possible wheels and not others. Supply current and torque per amp decide | EV-205 |

## Measurements that would help most

Ranked by how strongly they separate wheels that switch off from wheels that don't.

1. **The power adapter's label**: volts and amps. Free, no tools.
2. **Torque per amp and winding resistance.** Only if a base is opened anyway; not worth opening one for.
3. How long the wheel turns after a push, switched off: friction and inertia. Free.
4. The stock Tuner recording, for the update and settings messages.
5. What the wheel does right after a shut-off: does the light stay on, does the power button bring it back?

## Which tests prove little on their own

Listed in the [audit](../audit/2026-12-31-contradictions.md#circular-tests).
