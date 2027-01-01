# Base part 2: motor controller

Design facts only. **Nothing for this chip may run on hardware** until the gate in
[safety](../safety.md) is met.

## Chip

- Program at `0x08006000`, 53,248 bytes, effectively no free flash (EV-121, EV-122).
- **Not an STM32F1** (EV-158, corrects EV-095 and later notes). It uses a floating-point unit,
  four ADCs at `0x40020800`, `0x40020c00`, `0x40021800` and `0x40021c00`, and a DMA channel an
  STM32F1 lacks. Best match: Nations N32G455 (Cortex-M4F, four ADCs, 144 MHz). Inferred; the
  register addresses still need checking against its manual, and the chip marking is unread.

## What it does

- **Force effects.** Fourteen slots, 60 bytes each. Types 1 to 7 are constant force, ramp and
  periodic waves; 8 to 11 depend on wheel position or speed (spring, damper, inertia, friction;
  names inferred). Results are summed, scaled and passed through up to three filter stages.
- **Motor control.** The current-sensor interrupt reads two currents, turns them into the
  motor's rotating frame and sets three PWM outputs on timer 1 (EV-257). A second copy of that code for timer 8 and another
  motor is never set up.
- **Position.** An SPI2 magnetic sensor, selected by PE10. The angle is the first 14 of 24 bits, which fits an MT6701-style
  sensor (EV-238). Stock works out speed once per 15 readings.
- **Links.** `0x40015000` (likely UART6) to the main chip: messages `45 01` / `45 11` with
  settings, and the game's force-feedback reports passed through (`1b`, `1d`, `1e`). UART5 leads to the
  panel. UART4 is set up but never switched on (EV-238). The update command `36 02 03` is passed on, and **that is all: this chip
  neither stops its force nor restarts** (EV-235).
- **Saved data.** Sensor alignment at `0x0804f000`, center position at `0x0804e000`. A replacement
  must keep both.

- **Supply voltage.** The chip watches it: 24 V above what it read at the start, so near 48 V, it burns off power the motor
  pushes back, harder from about 52 V. Below 12 V it switches the motor off for good; above 45 V it only sets a flag (EV-181, EV-371). We found nothing that eases
  force when the voltage sags. The owner reports shut-offs under strong force on 1.9.x (EV-180);
  the cause is unknown, so a replacement must limit force before the supply gives up.

- **Force scaling.** Force drops to a tenth as one analog reading (ADC4 channel 6) falls. That
  looks like overheat protection, not a response to the supply (EV-185).
- **Hard hits.** `python -m openvelocity.motor_bench BASE_FILE` runs a straight and then a kerb on
  the stock program. Both 1.9.2 and the older unlabeled build ask for 84% of full force in one
  step, so the relax-when-still feature in 1.9.2 does not explain the shut-offs (EV-186). Force is
  refreshed every 1 ms. A ramp of 5 ms in the game cuts the largest step to a third and leaves the peak alone
  (EV-241). A wall hit that turns the force round asks for a change of about 150% of full force
  in one step (EV-190).

## Run on a simulated chip

`python -m openvelocity.vwheel generated/openfw stock-motor --stock FILE` runs this program between our two and a simulated motor
(EV-234). Simulation only.

- **Finding the center:** about 2 s to learn the currents' zero, then it turns the wheel one way at about 1.6 rad/s until the sensor
  passes the saved center. That takes 5 to 9 s, and up to a turn. If someone holds the wheel, it goes on waiting.
- **Strength:** up to half force the curve is 1.5 times as steep as a straight line, above that half as steep. Full constant force is 89% of
  the program's own limit of 7600 units. Square waves count double. The first 2 s after the center give a third (EV-241).
- **Timing:** a new force every 1 ms. It goes about a tenth too far, then settles within 20 ms. A very weak force is dropped after 0.1 s
  standing still (EV-241).
- **Springs and drag:** the spring and damper sliders work alone, and they also scale a game's springs and dampers. With a slider at 0 the
  game's effects of that kind do next to nothing. The game's overall gain and its inertia effect do nothing, and its friction effect makes the
  wheel turn more easily (EV-242).

## When the main chip goes silent

**Nothing stops the force** (EV-256). There is no check for how long ago the main chip last spoke. An effect ends by its own
duration. One without an end keeps its last strength for ever.

Our main program must therefore stop effects itself, and can't rely on the motor chip if it hangs. Its watchdog restart is what
limits the time.

## When the chip's own supply sags

A monitor on the chip's supply (about 2.9 V, inferred) has the highest priority. Its interrupt at `0x0800b3ec` **restarts the chip**
(EV-258). What the force does at that moment, how long the restart takes and what the main chip makes of it are unknown. It
**could** be part of what an owner sees as a shut-off under strong force (U-01). Nobody has measured that supply.

The main loop also refreshes a watchdog, but nothing in this program starts it; whether the loader does is unknown.

## Timing

A 100 us tick runs everything outside the current loop. The status message leaves at most every 1 ms (EV-257). The force loop runs
every 0.9, 1.8 or 2.5 ms, chosen from how long the loop itself takes.

## A second force engine

Messages `0a` to `0d` load up to 16 small programs, made of steps such as add, multiply, sine and compare, with a table of 1,024 values
(EV-259). They are only passed on in Xbox mode (inferred). PS5 has the same engine in this chip, but not the copy in its main chip.

## Start-up, interrupts, saved data

- **Start:** pins, clocks to 144 MHz, 100 us tick, sensor, PWM, current converters, link to the main chip, half a second or so of waiting,
  accessory ports, supply monitor.
- **Interrupts** (number): tick (15), supply monitor (17), end of a DMA transfer (30), motor current (34), PWM (41), lights (46),
  accessory ports (68, 69). Faults stop in an endless loop.
- **Saved:** `0x0804e000` center, `0x0804f000` start angle, `0x0806f000` sensor correction. A mark at `0x08005000`, below the program,
  selects a motor with 10 pole pairs instead of 5.
- **Off:** nothing is saved or shut down here. The main chip sends a message with all force settings 0 and then drops the power.

## Still open

Current-sensor scaling, motor constants, fault inputs, temperature and over-current limits,
and where the loader below `0x08006000` decides to start the program.
