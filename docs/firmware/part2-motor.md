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
  motor's rotating frame and sets three PWM outputs on TIM8.
- **Position.** An SPI2 magnetic sensor, selected by PC10, read with `a0 03`. That matches the
  MagnTek MT6835's read command from memory; its datasheet still needs checking. Stock keeps
  14 bits and works out speed once per 15 readings.
- **Links.** `0x40015000` (likely UART6) to the main chip: messages `45 01` / `45 11` with
  settings, and the game's force-feedback reports passed through (`1b`, `1d`, `1e`). UART4 and
  UART5 lead to accessories; the update command `36 02 03` is passed on to them too.
- **Saved data.** Sensor alignment at `0x0804f000`, center position at `0x0804e000`. A replacement
  must keep both.

- **Supply voltage.** The chip watches it: above about 24 V it seems to burn off power the motor
  pushes back, and it flags faults above 45 V and below 12 V (EV-181). We found nothing that eases
  force when the voltage sags. The owner reports shut-offs under strong force on 1.9.x (EV-180);
  the cause is unknown, so a replacement must limit force before the supply gives up.

- **Force scaling.** Force drops to a tenth as one analog reading (ADC4 channel 6) falls. That
  looks like overheat protection, not a response to the supply (EV-185).
- **Hard hits.** `python -m openvelocity.motor_bench BASE_FILE` runs a straight and then a kerb on
  the stock program. Both 1.9.2 and the older unlabeled build ask for 84% of full force in one
  step, so the relax-when-still feature in 1.9.2 does not explain the shut-offs (EV-186). Force is
  refreshed every 10 ms; a ramp needs tens of milliseconds to help and leaves the peak alone
  (EV-187). A wall hit that turns the force round asks for a change of about 150% of full force
  in one step (EV-190).

## Still open

Current-sensor scaling, motor constants, fault inputs, temperature and over-current limits,
and where the loader below `0x08006000` decides to start the program.
