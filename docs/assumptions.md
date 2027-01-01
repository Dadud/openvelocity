# Assumptions and unknowns

What the project relies on without proof, and what falls if it turns out wrong. **When a row
changes, review everything in its last two columns** and add the change to
[superseded.md](superseded.md).

Basis: *observed* (seen on a wheel), *read* (read from stock code), *simulated*, *inferred*, *none*.
Only *observed* says anything about the real wheel.

## Hardware

| ID | We assume | Basis | What would settle it | Rests on it: docs | Rests on it: code and tests |
|---|---|---|---|---|---|
| A-01 | The panel and main chips behave like an STM32F103 | read (EV-156, EV-160); marking unread. Stock runs its timers at 216 MHz and uses registers no STM32F103 has (EV-223). Those, the clock code and leftover texts point to the MH32F103 / Air32F103 family (EV-260, EV-301) | Photo of the chip markings | part3-panel, part4-main, open-firmware-plan | All of `openfw/`, every board model |
| A-02 | Our documented 72 MHz set-up works on that chip, after the stock loader has run | **seen once** on the wheel: our program starts and its serial links work (EV-347). USB needs the same crystal and is still unseen | USB with build 0.1.1 | openfw/README | `openfw/common/start.c`; both programs |
| A-03 | The motor chip is a Nations N32G455 | inferred (EV-158, EV-239) | Chip marking; register check against its manual | part2-motor | `vwheel/n32.py` follows what the program does with each register, so little |
| A-04 | The 55-byte frames on the main chip's USART3 come from the radio | **read** in the radio program (EV-250) and run (EV-240). It builds and sends exactly these 55 bytes | Listening to the line on an opened wheel | part1-radio, part4-main, architecture | `openfw/main` radio link; `radio_frame` in tests |
| A-05 | Those frames arrive without being asked for | **read** (EV-250) and run (EV-240): a timed task in the radio sends them | As A-04 | part4-main | `openfw/main` |
| A-06 | A frame comes at once after each rim message (about every 5 ms), and every 6.25 ms without one | read for the logic, inferred for the times: they rest on the radio library's usual 625 us tick (EV-250) | As A-04 | part1-radio, part4-main | Tests feed one every 2 or 5 ms; the 100 us end-of-frame rule |
| A-07 | The position sensor sends its 14 angle bits from the first clock, as an MT6701 does | framing read and run (EV-238); part inferred | Chip marking | part2-motor | `vwheel/n32.py` |
| A-08 | ADC4 channel 6 on the motor chip is a temperature | inferred (EV-185) | Board tracing | part2-motor | `motor_bench` holds it at "cool" |
| A-09 | The motor's supply is about 24 V. Extra voltage is burned off from 24 V above that, and below 12 V the motor goes off | 24 V rated is *observed* on the label (EV-222); the thresholds are code read, seen when run (EV-371), units inferred (EV-181) | Multimeter on the input | part2-motor | plant model |
| A-10 | Motor resistance, inductance, torque constant, inertia, friction | none | See [measurements](simulation/fidelity.md#measurements-that-would-help-most) | none | plant model uses ranges, never single values |
| A-11 | The base's image tags go to radio, motor, panel and main chips | inferred from content (EV-064, EV-095, EV-096) | Capture of a stock update; board tracing | firmware-update | `updater_sim`, `fwpatch` |

## Loader and recovery

| ID | We assume | Basis | What would settle it | Rests on it: docs | Rests on it: code and tests |
|---|---|---|---|---|---|
| A-20 | The base loader behaves like the pedals loader | inferred (EV-152). The deciding 5.6 KB is missing (EV-176) | A chip read-back, or an older update file | firmware-update, hardware-recovery | `updater_sim` and `installer` run each guess (EV-195, EV-198); `vwheel` starts chips the pedals way |
| A-21 | A power cut during an update leaves the wheel in the loader | inferred from A-20 | Supervised test on spare hardware | hardware-recovery | `updater_sim` |
| A-22 | The loader accepts an unsigned image | **seen** on the wheel, with stock changed by one byte (EV-346) and with our own program (EV-347) | Settled for the main chip | firmware-update | The whole custom-firmware route |
| A-23 | View held while USB is plugged in reaches the loader, even when the main program is broken | observed with a working main program (EV-324); inferred for a broken one. The vendor gives View for a PC and Menu for an Xbox (EV-325) | Reading the missing loader part | firmware-update, hardware-recovery | the `buttons` guess in `updater_sim`, `installer` |
| A-24 | The panel loader listens after any restart | inferred (EV-156) | As A-23 | part3-panel | `openfw/panel` recovery |
| A-25 | The two flash pages we use are free | read in the main program and most of the loader (EV-173, EV-177) | The missing loader part | decision 0007 | `openfw/main/settings.c` |
| A-26 | Rewriting stock brings back the factory state | none. Calibration, identity and console pairing are not in the update files | Read-back before and after on spare hardware | recovery | nothing may claim it |

## Simulation

| ID | We assume | Basis | What would settle it | Rests on it: docs | Rests on it: code and tests |
|---|---|---|---|---|---|
| A-30 | `thumb_sim` executes instructions correctly | **checked** against an independent emulator on 2026-12-31, for over 99% of the distinct instructions in our firmware | stays checked by `test_thumb_sim_oracle.py` | every "matches stock" claim | every firmware test |
| A-31 | Stock routines called on their own act as they do inside the running program | none: other tasks, interrupts and start-up state are left out | Running the whole stock image | EV-155, EV-157, EV-165, EV-168, EV-186 to EV-190 | the 19 tests that need the private files |
| A-32 | A register nobody modelled can read as 0 | none; convenient and unsafe | strict mode | none | `thumb_sim` and the older board models |
| A-33 | Serial data and DMA are instantaneous | wrong on purpose | modelled in the virtual wheel | none | the older board models |
| A-34 | The motor force loop runs every 0.9, 1.8 or 2.5 ms, chosen from its own run time, and the current loop 18,000 times a second | first read (EV-257, was 2 ms); a new force every 1 ms when run (EV-241), second inferred from settings | Done in simulation (EV-234); a wheel for the rest | part2-motor | `motor_bench` |
| A-35 | The motor chip sends its status at most every 1 ms | read (EV-257), seen when run (EV-234) | A wheel | part2-motor | `vwheel` motor stand-in uses 2 ms; the firmware only needs one within 100 ms |
| A-36 | When the main chip goes silent, the motor chip keeps the force of an effect without an end | read (EV-256) and simulated with stock's own program (EV-234) | A wheel | part2-motor | `vwheel` runs both cases; only "force kept" fits stock |
| A-37 | An instruction takes 1.6 clock cycles on average | guess; tests also use 2.5 | Timing on a chip | none | `vwheel` timing results |
| A-38 | The stand-in's force effects follow stock's | yes within 3%, short sine waves within 15%, compared with stock's own program in simulation (EV-241, EV-242). Dead bands and the end stop not compared | Comparing each effect with `stock-motor` | none | `vwheel` force results |
| A-39 | The extra registers of the main and panel chips do what is published for the Air32F103 and MH32F103 | public documents, matched to what stock writes (EV-223) | Chip marking | none | `vwheel/clone.py`, all stock runs |
| A-40 | The panel chip's own USB port is not connected to anything | none: stock's panel program switches it on, and no second device was seen on a real wheel | Board tracing | none | `vwheel` stock runs |

| A-52 | The motor chip's comparators and amplifiers never trip | none: the model leaves them quiet and doesn't act on them | Board tracing | none | `vwheel/n32.py` |
| A-54 | The radio maker's closed library does what its public examples say | inferred: names and roles of 20 or so calls | A wheel | part1-radio, rim | `vwheel/ch58.py`, `vwheel/ch32.py` |
| A-55 | The CH58x and CH32V208 radio registers do what the public iSLER project found | inferred: their code works on chips of this family; nobody shows the automatic answer our driver relies on | A development board or a wheel | own-radio, own-rim | `openfw/air/air.c`, `vwheel/air.py` |
| A-56 | Giving the flash its keys while it is open does no harm | inferred: stock's pedals program does it before its first save, and the manual doesn't say | A chip, or the clone's manual | pedals | `vwheel/f103.py` counts it |
| A-53 | The motor chip's converters read 41.2 A and 69 V at their end | inferred: the program's own factors 412 and 69 (EV-181, EV-234) | Measuring current | part2-motor | `vwheel/n32.py` |

## Behavior nobody can explain yet

| ID | Unknown | Why it matters |
|---|---|---|
| U-01 | Why the wheel switches off under strong force (EV-180, EV-184, EV-189) | Reliability is a project goal. Correlation with 1.9.x is not shown: it also happened on 1.7.8. One candidate: the motor chip restarts itself when its own supply sags (EV-258) |
| U-02 | Where the power and K-Drive buttons are read (EV-154) | Needed for the owner's power-button request |
| U-06 | What chip is on the board with the BOOT, DIO and CK pads | A recovery route was built on a guess (C-06) |

Answered: U-03 (EV-250 to EV-253), U-04 (EV-262) and U-05 (EV-254).
