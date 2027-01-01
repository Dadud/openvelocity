# How close the simulation is to the wheel

**It shows what programs do on a model. It never shows that a real wheel is safe.** The model's assumptions
are A-01 to A-54 in [assumptions](../assumptions.md).

## The virtual wheel, part by part

`python -m openvelocity.vwheel` runs these together on one clock. The same seed gives the same run.

| Part | How it is modelled | Missing | Trust |
|---|---|---|---|
| Our main and panel programs | The compiled programs, instruction by instruction. The interpreter is checked against another emulator (EV-201) | | High |
| Main and panel chips | From ST's public manual: clock start, clock gating, serial, DMA, flash and its delays, watchdog, converter, USB. Unknown registers stop the run | Exact instruction time, faults inside interrupts, bus conflicts. The real chip is likely a clone (EV-223); its extra registers follow public documents (A-39) | Medium |
| Serial lines | Every byte takes its time; wrong speed, noise, loss and delay | Electrical levels | High for timing |
| Computer | USB requests, polling, repeats, sleep and unplugging | Windows and Linux drivers, bus errors | Medium |
| Motor chip | **A stand-in** from documented messages, in every scenario but one | Faults and the end stop. Its forces follow stock's own program within 3%, short sine waves within 15% (EV-241, EV-242) | Medium |
| Stock's motor program | `stock-motor` only: the owner's private file, unchanged, on a model of its chip, sensor and three-phase motor (`vwheel/n32.py`) | Comparators and amplifiers (A-52), the sensor's errors, cogging. Current scale and motor numbers are inferred or guessed (A-10, A-53) | Medium for logic, low for amps |
| Our motor program | `own-motor`, `own-wheel` and the two beside them: on the same chip and motor as stock's (EV-371 to EV-373) | As above. A fault is put into the readings, not made by the parts | Medium for logic, **none for safety** |
| Radio and rim | **A stand-in** that sends the 55-byte frame, in every scenario but two | Everything else | Medium: our main program answers it as it answers stock's own (EV-240) |
| Stock's radio program | `stock-radio` and `stock-rim` only: the owner's private file on a RISC-V interpreter checked against another emulator (`vwheel/ch58.py`) | The radio itself and its maker's library (A-54). The pedals are a stand-in. Times are inferred (A-06) | Medium |
| Stock's rim program | `stock-rim` only: the owner's private file, unchanged, on a model of its chip (`vwheel/ch32.py`, EV-244) | As for the radio. The F1 rim, the rim's loader, counts per click of a dial | Medium |
| Pedals | In `own-pedals` our program, and beside it stock's with **its own loader**, the owner's private file unchanged, on a model of the chip (`vwheel/pedals.py`, EV-367, EV-368). Elsewhere a stand-in that sends three numbers | The sensors. Writing the flash keys twice is taken as harmless (A-56) | Medium |
| Display | **A stand-in** for the commands we use. `vwheel/screen.py` draws the pages from the owner's private files (EV-247) | Its own program and font, in no file we have. Touch, timing, how see-through pictures blend | Medium for commands |
| Motor, supply, heat | Textbook equations over ranges | Real numbers. Almost all are guesses (A-10) | **None for a verdict**: results are never better than INCONCLUSIVE |
| Loader | A stand-in that takes the Tuner's packets over the simulated USB cable and writes flash at the chip's speed, with a switch for each guess (`vwheel/loader.py`, EV-207) | The deciding 5.6 KB, the links that carry blocks to the other chips, how long it takes to appear. After an update stock waits for its button here; the real wheel started alone (EV-344) | Low: per guess |
| Stock main and panel programs | The owner's private file, unchanged, on the same chip models, also after a simulated update (EV-224, EV-225) | A comparison with a real wheel's timing. One run with all four of stock's programs | Medium |
| Headphone chip, console chip | Stand-ins that answer enough for stock to start. The console one says "I'm here" and nothing else | Everything else, on purpose | None |

**Force has separate levels**, kept apart in the plant: what the game sends, torque asked for, current target,
current, torque at the magnets, movement. `motor_bench` stops at the second.

## The biggest gaps, in order

1. No motor number was measured, and of the supply only the rating is known.
2. The loader's decision is unknown.
3. The radio's times are inferred, and the pedals and the screen are stand-ins.

**What stays a stand-in, and why:** the 5.6 KB of the loader, because no file holds it; the console chip, on purpose, because
it only says "I'm here"; the radio's hardware and its maker's library, which is
undocumented; and the screen, because its own program is in none of the files we have. They hold only its pictures and pages.

## What it has shown so far

| Finding | Evidence |
|---|---|
| Both programs start together, reach a computer and the display, and miss no millisecond, even at 2.5 clocks per instruction | EV-202 |
| If our main program hangs under force, the force can stay until the watchdog acts: 0.2 s, up to 0.27 s with a slow watchdog clock (it was 1.6 s) | EV-203, EV-213 |
| Noise can change a force unnoticed, because stock's message has no check sum | EV-204 |
| In 22 drives our programs miss no millisecond. A game that freezes leaves its last force on, and a frozen or jumped position goes unnoticed. Stock's main program does the same, and the two agree within 1% in torque | EV-217, EV-218, EV-233 |
| A wall hit at full strength switches off some possible wheels and not others. Torque per amp decides | EV-243 |
| Stock main and panel run, and give the same buttons and forces as ours | EV-224 |
| Stock's motor program turns the wheel by itself to find the center, keeps its force when the link is cut, and ignores the update message. **The owner's wheel makes that turn too** (EV-330) | EV-234, EV-235 |
| With the spring or damper slider at 0, stock lets a game's springs and dampers do next to nothing | EV-242 |
| Stock's radio program sends our main program what the stand-in did | EV-240 |
| A simulated update from ours back to stock leaves every byte right, and stock starts | EV-225 |

## Measurements that would help most

Ranked by how strongly they separate wheels that switch off from wheels that don't.

1. **Torque per amp and winding resistance.** Only if a base is opened anyway; not worth opening one for.
2. How long the wheel turns after a push, switched off: friction and inertia. Free.
3. The stock Tuner recording, for the update and settings messages.
4. What the wheel does right after a shut-off: does the light stay on, does the power button bring it back?

## Which tests prove little on their own

Listed in the [audit](../audit/2026-12-31-contradictions.md#circular-tests).
