# What the motor's safety review needs

For the person who reviews [our motor program](firmware/own-motor.md) before it may drive a real motor. The gate itself is in [safety](safety.md#path-out-of-these-prohibitions-roadmap-gates).
**Nothing on this page has been done on real hardware, and nothing here permits it.**

The reviewer should know motor drives (three-phase power stages, field-oriented control) and be independent: neither the owner nor an agent that wrote the code.

## The gate, item by item

| Required | What we can show, in simulation | What is missing |
|---|---|---|
| Hardware power cutoff | Nothing | A switch or contactor in the motor's supply that no program can hold closed. The wheel's own power button is read by a program, so it doesn't count |
| Emergency stop | Nothing | A button within reach that opens that cutoff |
| Watchdog | A program that stops restarts the chip after 0.2 s, with the stage off (EV-376). **Until then the last voltages stay on**: if the wheel turns at that moment it brakes hard, up to 27 A in the model with its guessed motor | Whether 0.2 s is short enough, and whether the power stage really is off while the chip restarts, measured at its outputs |
| Disconnect to a safe state | Main chip silent: no force within 0.26 s (EV-373) | The same with the plug pulled, under load |
| Sensor faults | Jumping or silent: the stage goes off (EV-373) | **A frozen sensor isn't noticed.** The reviewer decides whether that is acceptable |
| Heat and current | Off after 10 ms above a measured 36 A (EV-373) | The true scale of the readings (A-53), whether the comparators trip (A-52), the temperature sensors |
| Mechanical fixture | Nothing | Base bolted down, no rim and no hands, a guard around the shaft, later a brake to load it |
| Conservative limits | Stock's or stricter ([list](firmware/own-motor.md#different-from-stock)) | A much lower limit for first tests, set by the reviewer and backed by the bench supply's own current limit |

## Order we propose

Each step needs the one before it, and the reviewer may change it. It needs a second base or a bare motor board. The owner has one wheel and doesn't want to buy another, so **this has to be someone else's hardware**.

1. **On paper.** Read the code, this page and the [runs](firmware/own-motor.md#what-is-shown-in-simulation). Trace the board: gate drivers, shunt, comparators, brake resistor.
2. **Chip powered, motor supply off.** Look at the six gate signals on an oscilloscope: dead time, and all off at reset, at start, in every fault and when the chip stops.
3. **Motor supply from a current-limited bench supply, no motor.** Compare the chip's volts and amps with a meter. This settles A-53.
4. **Motor in the fixture, lowest limit.** Turn slowly, then cause each fault in the table on purpose. Cut the power first, by hand, to see that the cutoff works.
5. **Up to stock's limits, never above**, with temperature logged.

**Stop for good** if the cutoff ever fails to stop the motor, the stage is on when it should be off, or a reading differs from the meter by more than the reviewer allows.

## To hand over

Source and build steps, the runs and their output, [assumptions](assumptions.md) A-10, A-52 and A-53, and the list of [what no simulation can settle](firmware/own-motor.md#what-no-simulation-can-settle).
The reviewer writes down what was tried, on which hardware and build (SHA-256), what was measured, and a yes or no for each row above.
