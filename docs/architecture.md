# The wheel's chips and links

An overview. Details and evidence are on the linked pages. All of it was read from the
programs; no chip marking has been read and no line has been measured.

```text
              USB                4 Mbaud              UART4/5 (likely)
 computer <--------> MAIN CHIP <----------> MOTOR CHIP <----------> panel, accessories
                      |  |  |                 |-- position sensor, current sensors, motor
             460800 --+  |  +-- I2C: headphone audio, console authentication
             display     |
                         +-- 921600: 55-byte frames from the RADIO <~~~> rim, phone app
                                                            |-- pedals, accessories
```

| Chip | Program | What it is | Does | Ours |
|---|---|---|---|---|
| Main | [part 4](firmware/part4-main.md), tag `80` | Behaves like an STM32F103 (inferred) | USB, menus, profiles, end stops, power | Written, runs in simulation |
| Motor | [part 2](firmware/part2-motor.md), tag `a0` | Not an STM32F1; likely Nations N32G455 (inferred) | **Computes every force effect** and drives the motor | None; design facts only |
| Panel | [part 3](firmware/part3-panel.md), tag `b0` | Behaves like an STM32F103 (inferred) | Switches, dials, 18 lights | Written, runs in simulation |
| Radio | [part 1](firmware/part1-radio.md), tag `c0` | WCH CH58x (library string) | Gathers rim, pedals, panel and accessories into the 55-byte frame; 2.4 GHz to the rim, Bluetooth to the phone app | [Ours](firmware/own-radio.md), simulation only |
| Rim | [rim](firmware/rim.md) | WCH CH32V20x (library string) | Rim buttons, paddles, dials | None planned |
| Display | [VP map](display/vp-map.md) | DWIN DGUS II, own system | Pages the main chip selects | Pages only |
| Pedals, shifter | [pedals](firmware/pedals.md), [shifter](firmware/shifter.md) | ARM Cortex-M | Own controls | None planned |

**Force takes this path:** game, USB, main chip (passes it on), motor chip (effects, filters, current),
motor. So our main program can limit or shape what a game asks for, but not how the motor follows it.

A Wi-Fi module hangs on the main chip's UART4 (EV-254). Every function is listed under
[firmware/functions](firmware/functions/README.md).

**Still open:** where the power and K-Drive buttons are read (U-02), and what sits on the board with the BOOT, DIO and CK pads (U-06). See
[assumptions](assumptions.md).
