# Base part 3: control panel

Facts used to write [`openfw/panel`](../../openfw/README.md) (EV-156, EV-157). Read from the
stock program and from running its start-up code in simulation.

## Chip

STM32F103-compatible, flash program at `0x08010000` (36 KB slot), 8 MHz crystal. The stock
light timing only works out if the timers run at 216 MHz, three times an STM32F103's limit,
and the start-up code unlocks undocumented registers (`0x40016c00`, `0x400210f0`). That points
to a faster clone. The MegaHunt MH2103A / Air32F103 family is advertised at 216 MHz (inferred;
chip marking not read). The main program holds the same unlock values.

## Pins

| Pin | Use | Pressed | Report |
|---|---|---|---|
| PB14, PB4, PB5, PB6, PB7 | T1 to T5 | PB14 high, others low | byte 2, bits 0 to 4 |
| PB13, PB8, PA15 | B1, B2, B3 | low | byte 2, bits 5 to 7 |
| PB3 | B4 | low | byte 3, bit 0 |
| PB13 again | B1, from its interrupt | low | byte 3, bit 7 |
| PA0 and PA1 (TIM2) | First dial | | byte 4 |
| PA6 and PA7 (interrupts) | Second dial | | byte 5 |
| PA8 and PA9 (TIM1) | Third dial | | byte 6 |
| PA10, PB15, PB12 | Read but never reported | low | none |
| PB1 (TIM3 channel 4, DMA1 channel 3) | 18 WS2812 lights | | |
| PA2, PA3 (USART2, DMA1 channels 7 and 6) | Link to the base | | 921600 baud |

All inputs use pull-ups except PB14, which uses a pull-down. The three unreported pins are the
best candidates for the power button, K-Drive or dial presses.

## Messages

Sent every 5.1 ms: `80 36`, two button bytes, three signed dial movements, `01`, then a 16-bit
sum of the first eight bytes. A dial movement of 4 or more counts is repeated in 11 reports.

Received, ending with a short silence on the line:

| Bytes | Effect |
|---|---|
| `36 02 03` | Restart after 2 ms. Our main program sends these bytes, and stock's panel obeys them (EV-199). Stock saves no flag first, so the panel's loader must listen for an update after any restart (inferred). If so, a broken panel program is recoverable. |
| `45 a0 nn` | Lights off for 0, yellow (200, 200, 0) otherwise |
| `03 21 r g b` + 16-bit sum | All lights to one color |

A watchdog restarts the chip after about 1.6 seconds without a sign of life.
