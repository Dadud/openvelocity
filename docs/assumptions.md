# Assumptions and unknowns

What the project relies on without proof, and what falls if it turns out wrong. **When a row
changes, review everything in its last two columns** and add the change to
[superseded.md](superseded.md).

Basis: *observed* (seen on a wheel), *read* (read from stock code), *simulated*, *inferred*, *none*.
Only *observed* says anything about the real wheel.

## Hardware

| ID | We assume | Basis | What would settle it | Rests on it: docs | Rests on it: code and tests |
|---|---|---|---|---|---|
| A-01 | The panel and main chips behave like an STM32F103 | read (EV-156, EV-160); marking unread. Stock runs it at 216 MHz with registers no STM32F103 has, which points to the Air32F103 or MH32F103 family (EV-223) | Photo of the chip markings | part3-panel, part4-main, open-firmware-plan | All of `openfw/`, every board model |
| A-02 | Our documented 72 MHz set-up works on that chip, after the stock loader has run | none | First run on spare hardware | openfw/README | `openfw/common/start.c`; both programs |
| A-03 | The motor chip is a Nations N32G455 | inferred (EV-158) | Chip marking; register check against its manual | part2-motor | `motor_bench` runs only its CPU code, so little |
| A-04 | The 55-byte frames on the main chip's USART3 come from the radio | **inferred.** EV-141 proves only that one device sends them. The radio's known messages are 64 bytes (EV-142) and don't match | Listening to the line on an opened wheel; finding the 55-byte builder in the radio image | part4-main (stated as fact until 2026-12-31), bus-topology | `openfw/main` radio link; `radio_frame` in tests |
| A-05 | Those frames arrive without being asked for | inferred: no request found | As A-04 | part4-main | `openfw/main`: with a wrong guess, rim and pedals stay dead |
| A-06 | The frame's rate and spacing | none | As A-04 | none | Tests feed one every 2 or 5 ms; the 100 us end-of-frame rule |
| A-07 | The position sensor is an MT6835 | inferred (EV-159) | Chip marking | part2-motor, open-firmware-plan | nothing yet |
| A-08 | ADC4 channel 6 on the motor chip is a temperature | inferred (EV-185) | Board tracing | part2-motor | `motor_bench` holds it at "cool" |
| A-09 | The motor's supply is about 24 V, braked above and faulted at 45 and 12 | 24 V rated is *observed* on the label (EV-222); the thresholds are code read, units inferred (EV-181) | Multimeter on the input | part2-motor | plant model |
| A-10 | Motor resistance, inductance, torque constant, inertia, friction | none | See [measurements](simulation/fidelity.md#measurements-that-would-help-most) | none | plant model uses ranges, never single values |
| A-11 | The base's image tags go to radio, motor, panel and main chips | inferred from content (EV-064, EV-095, EV-096) | Capture of a stock update; board tracing | firmware-update | `updater_sim`, `fwpatch` |

## Loader and recovery

| ID | We assume | Basis | What would settle it | Rests on it: docs | Rests on it: code and tests |
|---|---|---|---|---|---|
| A-20 | The base loader behaves like the pedals loader | inferred (EV-152). The deciding 5.6 KB is missing (EV-176) | A chip read-back, or an older update file | firmware-update, hardware-recovery | `updater_sim` and `installer` run each guess (EV-195, EV-198); `vwheel` starts chips the pedals way |
| A-21 | A power cut during an update leaves the wheel in the loader | inferred from A-20 | Supervised test on spare hardware | hardware-recovery | `updater_sim` |
| A-22 | The loader accepts an unsigned image | inferred from A-20; no known hash constants found (EV-104) | As A-20 | firmware-update | The whole custom-firmware route |
| A-23 | View and Menu held at power-on reach the loader | inferred: the loader sets both pins up as inputs (EV-200, corrects EV-151) | Supervised test on spare hardware | firmware-update, hardware-recovery | the `buttons` guess in `updater_sim`, `installer` |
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
| A-34 | The motor force loop runs every 2 ms, the current loop 18,000 times a second | first read, second inferred from settings | Timer set-up in the motor image | part2-motor | `motor_bench` |
| A-35 | The motor chip sends its status every 2 ms | none | Timer and send code in the motor image | none | `vwheel` motor stand-in; the firmware only needs one within 100 ms |
| A-36 | What the motor chip does when the main chip goes silent | EV-182 found a check on the main chip's messages in 1.9.2, not what it does | Reading that check in the motor image | none | `vwheel` runs both cases: force kept, force dropped |
| A-37 | An instruction takes 1.6 clock cycles on average | guess; tests also use 2.5 | Timing on a chip | none | `vwheel` timing results |
| A-38 | The stand-in's force effects follow stock's | formulas from the public HID standard; position and speed scales guessed | Comparing with `motor_bench` in the archive | none | `vwheel` force results |
| A-39 | The extra registers of the main and panel chips do what is published for the Air32F103 and MH32F103 | public documents, matched to what stock writes (EV-223) | Chip marking | none | `vwheel/clone.py`, all stock runs |
| A-40 | The panel chip's own USB port is not connected to anything | none: stock's panel program switches it on, and no second device was seen on a real wheel | Board tracing | none | `vwheel` stock runs |

## Behavior nobody can explain yet

| ID | Unknown | Why it matters |
|---|---|---|
| U-01 | Why the wheel switches off under strong force (EV-180, EV-184, EV-189) | Reliability is a project goal. Correlation with 1.9.x is not shown: it also happened on 1.7.8 |
| U-02 | Where the power and K-Drive buttons are read (EV-154) | Needed for the owner's power-button request |
| U-03 | What the RISC-V radio and rim programs do on their links | Half of the wheel's controls pass through them |
| U-04 | Whether pedals use the chip's own converter: EV-069 found no ADC address, EV-126 found 15 | Pedal model. Re-run the scan on the pedals image |
| U-05 | Where the Wi-Fi code sends: see [C-05](audit/2026-12-31-contradictions.md) | It may share a port with the display, or be unused |
| U-06 | What chip is on the board with the BOOT, DIO and CK pads | A recovery route was built on a guess (C-06) |
