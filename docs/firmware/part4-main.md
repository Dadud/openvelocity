# Base part 4: main chip

Facts used to write [`openfw/main`](../../openfw/README.md) (EV-160 to EV-165). Read from the
stock program, from running its start-up code in simulation, and from the motor chip's side of
the link. The chip is the same family as the [panel's](part3-panel.md): STM32F103-compatible,
8 MHz crystal, program at `0x08010000`, saved settings at `0x08039000` and `0x0803c000`.

## Pins

| Pin | Use |
|---|---|
| PC4, PB0, PC5 | View, Menu, Share. Low when pressed |
| PA7 | Reported as GUIDE. Low when pressed |
| PA0 | Reported as ENGINE (HID button 36) after 2.5 s. Low for 30 s switches off. **Likely the power button** (inferred) |
| PA1 | A button stock reads but we haven't matched to a control |
| PA5 | Analog. Reads near 0 while the power button is held; this starts the wheel |
| PA8 | High while the wheel is on, raised once the motor link is ready. Likely motor and radio power (inferred) |
| PA4 | High while on |
| PA10 | Power light, through the pin's pull resistor. Blinks when off |
| PB14 | High during start-up, then low. Likely radio reset (inferred) |
| PB1 | Something plugged in (stock waits 2.5 s) |
| PB6, PB7 | USART1 to the motor chip, 4,000,000 baud |
| PB10, PB11 | USART3 to the radio, 921,600 baud |
| PB8, PB9 | I2C to the headphone audio chip and the console authentication chip. We leave both alone |
| PA11, PA12 | USB |

Stock ignores its own buttons until they've been held for 200 ms (20 checks, 10 ms apart), so a quick
tap on View, Menu, Share or GUIDE does nothing. That and the 2.5 s on PA0 may be why taps on
POWER and K-DRIVE sent nothing (EV-144).

## Messages: motor chip

Sums are 16-bit totals of all bytes before them, low byte first.

| Direction | Bytes | Meaning |
|---|---|---|
| from motor | `25 01`, 28 bytes, sum | Status, 30 bytes in all. Byte 2: bit 5 position known, bit 2 finding it. 4–7 position (45.5 per degree, left positive). 8–12 panel bits and dials. 13 accessory types. 14–19 throttle, brake, clutch. 20–27 two accessories |
| from motor | `1b 01 00`, `1d 02 00`, `1e 03 00` | Got it, for the three force messages below |
| to motor | `45 0f 00 00` | Find the position. Repeated until byte 2 answers |
| to motor | `45 01`, 14 bytes, sum | Settings, 18 bytes. 2–3 end-stop torque (stock limits it to ±9500), 4–5 rotation in degrees, 7–15 strength, filter, lights |
| to motor | `45 02 nn` …, sum | Center calibration, step 1 or 2 |
| to motor | `1e 03 <counter>` + 21 bytes | A force report from the game, as received. Acted on when the counter changes |
| to motor | `1d 02 <counter>` + 5 bytes | Create an effect |
| to motor | `1b 01 <counter>` + 64 bytes | Other settings from the computer |
| to motor | `25 00 e0 00` | Clears a state; purpose unknown |
| to motor | `36 02 03` | Restart into the loader, passed on to the panel |

**The end stop is only as real as this link:** the main chip works out its torque and sends it in the
settings message.

## Messages: radio

One 55-byte frame, each part with its own check:

| Bytes | Part |
|---|---|
| 0–20 | Rim, `24 01`. 4–6 buttons, 8–11 analog paddles, 12 and 13 dials, 14 low byte of the sum of 0–13. `24 02` is the F1-style rim |
| 21–32 | Pedals, `23 01` or `23 11`. Throttle, brake, clutch, then sum |
| 33–42 | Panel, `80 36`, as in [part 3](part3-panel.md) |
| 45–54 | Two accessories of 4 bytes, then their types. Type 2 is a shifter or handbrake |

We haven't seen stock ask the radio for this, so it probably arrives on its own (inferred).

## Getting back to the loader

In PC mode, `67 64` sends `36 02 03` to the motor chip, waits 90 ms, sets the first byte at
`0x08039000` to 1 and restarts. **It erases nothing.** In console mode a different routine sets
that byte to 2 and also erases `0x08030000` to `0x08037000` (EV-164, corrects EV-150). What the
base loader does with 1 or 2 is in the part of it we don't have.

## Still open

- PC7, PA9, PB2 and the display and Wi-Fi links.
- What PA0, PA1 and PA7 are printed as on the wheel.
- Whether the radio needs any message before it sends.
