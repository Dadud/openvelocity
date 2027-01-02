# Base part 4: main chip

Facts used to write [`openfw/main`](../../openfw/README.md) (EV-160 to EV-168). Read from the
stock program, from running its start-up code in simulation, and from the motor chip's side of
the link. The chip is the same family as the [panel's](part3-panel.md): STM32F103-compatible,
8 MHz crystal, program at `0x08010000`, saved settings at `0x08039000` and `0x0803c000`.

## Pins

| Pin | Use |
|---|---|
| PC4, PB0, PC5 | View, Menu, Share. Low when pressed |
| PA7 | Reported as GUIDE. Low when pressed |
| PA0 | Reported as ENGINE (HID button 36) after 0.25 s, until 0.05 s after release. Low for 3 s switches off (EV-226). **Likely the power button** (inferred) |
| PA1 | A button stock reads but we haven't matched to a control |
| PA5 | Analog. Reads near 0 while the power button is held; this starts the wheel |
| PA8 | High while the wheel is on, raised once the motor link is ready. Likely motor and radio power (inferred) |
| PA4 | High while on |
| PA10 | Power light, through the pin's pull resistor. Blinks when off |
| PB14 | High during start-up, then low. Likely radio reset (inferred) |
| PB1 | Something plugged in (stock waits 0.25 s) |
| PB6, PB7 | USART1 to the motor chip, 4,000,000 baud |
| PB10, PB11 | USART3, 921,600 baud, to the radio, which sends the 55-byte frames (EV-250) |
| PB8, PB9 | I2C to the headphone audio chip and the console authentication chip. We leave both alone |
| PA11, PA12 | USB |

Stock ignores its own buttons until they've been held for 20 ms (20 checks, 1 ms apart). The
0.25 s on PA0 may be why quick taps on
POWER and K-DRIVE sent nothing (EV-144).

## Messages: motor chip

Sums are 16-bit totals of all bytes before them, low byte first.

| Direction | Bytes | Meaning |
|---|---|---|
| from motor | `25 01`, 28 bytes, sum | Status, 30 bytes in all. Byte 2: bit 5 position known, bit 2 finding it. 4–7 position (45.5 per degree, left positive). 8–12 panel bits and dials. 13 accessory types. 14–19 throttle, brake, clutch. 20–27 two accessories |
| from motor | `1b 01 00`, `1d 02 00`, `1e 03 00` | Got it, for the three force messages below |
| to motor | `45 0f 00 00` | Find the position. Repeated until byte 2 answers |
| to motor | `45 01`, 14 bytes, sum | Settings, 18 bytes. 2–3 end-stop torque (stock limits it to ±9500), 4–5 rotation in degrees. Percentages: 7 force, 8 smoothing, 9 damper, 10 spring. 11–13 light color. 14 never used by the motor chip. 15 is 1 while the rim is heard: each rim message sets a count back to 0, and the mark goes after 15 settings (EV-389) |
| to motor | `45 02 nn` …, sum | Center calibration, step 1 or 2 |
| to motor | `1e 03 <counter>` + 21 bytes | A force report from the game, as received. Acted on when the counter changes |
| to motor | `1d 02 <counter>` + 5 bytes | Create an effect |
| to motor | `1b 01 <counter>` + 64 bytes | Other settings from the computer |
| to motor | `25 00 e0 00` | Clears a state; purpose unknown |
| to motor | `36 02 03` | Restart into the loader, passed on to the panel |

**End stops.** Past half the rotation plus 100 counts, the main chip asks for 5.7 torque units per
count, at most 9500, and a third of that for up to 2 seconds in some cases (EV-226). The motor chip also has an end
stop of its own from the rotation it was given (EV-167).

Stock's choices for force, damper and spring are 25, 50, 75 or a custom percentage. For smoothing
they are 100, 60, 80 or custom. Stock leaves at least 0.4 ms between messages to the motor chip.

## Force reports

Bytes of the game's reports as the motor chip reads them, report number first (EV-166). All numbers
are 16 bits, low byte first, unless noted.

| Report | Bytes |
|---|---|
| 1 set effect | 1 slot, 2 type (1 to 11), 3–4 duration, 9 gain (one byte), 11 axes, 12 and 13 direction (255 is a full turn) |
| 2 envelope | 1 slot, 2 attack level, 4 fade level, 6 attack time, 8 fade time |
| 3 condition | 1 slot, 2 axis, then offset, two coefficients, two saturations, dead band |
| 4 periodic | 1 slot, 2 magnitude, 4 offset, 6 phase, 8 period |
| 5 constant, 6 ramp | 1 slot, 2 level; for ramps 4 is the end level |
| 10 operation | 1 slot, 2 is 1 start, 2 start alone, 3 stop. 3 repeats, 255 for endless |
| 11 free | 1 slot, or 255 for all |
| 12 device | 1 enable, 2 disable, 3 stop all, 4 forget all, 5 pause, 6 continue |
| 13 | Overall gain, one byte |

Four things in stock that our program works around:

- **It never checks the slot number** in reports 1 to 6. A bad one writes elsewhere in memory. Ours checks.
- **Stopping an effect also marks its slot free**, so a new effect can take over one the game still
  has. Ours hands out slots itself and never sends `1d 02`; the motor chip doesn't need it.
- **Starting multiplies the stored duration by the repeats every time.** Ours sends the original again first.
- Stock tells the computer that envelope times and periods are 32 bits, but the motor chip reads
  16. Fade time is lost. Ours declares 16.

Slots 1 to 13 are usable, although stock's USB description says 14.

**What computers expect** (EV-169). There's no Microsoft document that lists it, so this comes from
Linux's `hid-pidff` and from Wine's driver, which was written by testing Windows:

- The slot range must start at 1. Linux works out the number of effects from it.
- Windows writes -1 for a value it can't express, such as an endless duration. Ours caps those.
- The state report (playing, paused, enabled) can be declared and never sent. Stock does that, and
  so do we. Windows then keeps track of what is playing by itself.

## Messages: the 55-byte frame

The [radio](part1-radio.md#the-55-byte-message) builds it and sends it by itself, at least every 6.25 ms (EV-250; the time is
inferred). The first ones come before the main chip has finished starting. Stock restarts its receiver after 15 ms of silence.

One 55-byte frame, each part with its own check:

| Bytes | Part |
|---|---|
| 0–20 | Rim, `24 01`. 4–6 buttons, 8–11 analog paddles, 12 and 13 dials, 14 low byte of the sum of 0–13. `24 02` is the F1-style rim |
| 21–32 | Pedals, `23 01` or `23 11`. Throttle, brake, clutch, then sum |
| 33–42 | Panel, `80 36`, as in [part 3](part3-panel.md) |
| 45–54 | Two accessories of 4 bytes, then their types. Type 2 is a shifter or handbrake |

### To the radio

| Bytes | Effect |
|---|---|
| `24 01 01 01` …, 12 bytes | Switch the rim off |
| `24 0f` …, 20 bytes | Rim light colors |
| `24 0a` …, 68 bytes | Passed on to the rim |
| `24 0e` | Start pairing |
| `23 01 02 02` | To the pedals |
| `d0` to `d3` | Answers for the phone app |

None of these is needed before the radio sends (EV-250).

## Getting back to the loader

In PC mode, `67 64` sends `36 02 03` to the motor chip, waits 90 ms, sets the first byte at
`0x08039000` to 1 and restarts. **It erases nothing.** In console mode a different routine sets
that byte to 2 and also erases `0x08030000` to `0x08037000` (EV-164, corrects EV-150). What the
base loader does with 1 or 2 is in the part of it we don't have.

## Display link

USART2 is the display, at 460800 baud on PA2 and PA3 (EV-170). It speaks DWIN's DGUS II: `5A A5`,
length, `82` write or `83` read, address, data, high bytes first. Stock's commands (EV-171):

| Bytes | Effect |
|---|---|
| `5A A5 07 82 00 84 5A 01 00 PAGE` | Show a page |
| `5A A5 04 82 00 82 PERCENT` | Brightness |
| `5A A5 04 83 00 80 02` | Read the setup word. If the last two bits of the reply aren't 1, the picture is turned |
| `5A A5 07 82 00 80 5A 00 00 29` | Turn it back |

Pages and variables are in the [VP map](../display/vp-map.md). Saved data lives at `0x08039000` and
`0x0803C000`. We found no use of `0x0803E000` to `0x0803EFFF`; our settings go there (EV-173).
The part of the base loader we have doesn't use them either (EV-177).

## Wi-Fi

**UART4, 115,200 baud, on PC10 and PC11** (EV-254), with PD2 and PC12 as control pins. The program stays silent until the module says
`ready`, asks its version with `AT+GMR`, and waits for `WIFI CONNECTED`. If an exchange stalls for 3 s, **the main chip restarts
itself**. The program does nothing more with Wi-Fi than that. We leave the port alone.

## Start-up, switch-off, interrupts, saved data

**Start** (EV-261):

1. 520 ms wait, clocks to 216 MHz, pins, all power pins low, 500 ms wait.
2. **"Off" is this step.** It looks once per millisecond and goes on after PA7 has been low 51 times in a row, or PA5 below 30 for 31
   times. After a watchdog restart it goes on without a button. The power light on PA10 blinks meanwhile.
3. Motor link at 4,000,000 baud, then radio link.
4. PA8 high, PB14 low, 300 ms wait.
5. Headphone audio chip and console chip, 100 ms wait, Wi-Fi port, display port, PA4 high.
6. Settings from flash, then USB, then the endless loop.

**Switch-off:** sound off, lights off, three times `45 f0 01` (stock's motor program ignores it), "off" to the rim and a motor message with every force setting
0, then PA8, PA4 and PA10 low. It waits until PA5 and PA7 are let go and restarts itself, which ends in step 2. A computer that
sleeps for 1 s has the same effect, but then the computer can also wake the wheel.

**Restart** (center calibration, some settings, the console): the same without telling the others, through a watchdog of about 0.15 s.

**Interrupts** (number): pins (22, 39), headphone sound (30, 73), USB (36, 58), motor link (53), display (54), radio (55), lights (72),
timers (44, 46, 66, 70, 71). Only timer 7 runs jobs. A program fault stops in an endless loop.

**Saved:** `0x08039000`, 120 bytes with the update mark first; `0x0803c000`, ten profiles of 150 bytes behind a mark.
Both are written 3 s after the last change, so a change is lost if the power goes before that.

## Toggle switches

The panel reports where T1 to T5 sit in every message, and the motor chip or the radio passes that on
unchanged. The main program then changes it, by one setting per switch in each profile (EV-199):

| Setting | What the computer sees |
|---|---|
| 0 | The switch's position |
| 1 | On at one flick, off at the next |
| 2 | A tap of 22 messages, about 22 ms |

The owner's wheel behaves like setting 2. Ours gives the game a 50 ms tap and keeps the position for
binds and the screen.

## Still open

- PC7, PA9 and PB2.
- What PA0, PA1 and PA7 are printed as on the wheel.
