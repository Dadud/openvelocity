# Report layouts read from the stock Tuner

How the stock Windows Tuner (`VelocityOneTuner.dll`, SHA-256 `987a51c9…02fc`, app 1.1.13.0)
unpacks what the wheel sends. This is static analysis of the app, checked where possible
against the archived HID descriptor (EV-035, EV-056) and the idle capture (EV-062). **No
Tuner exchange has been captured yet**, so treat names as the Tuner's, not as tested behavior.

Byte offsets include the report ID: byte 0 is the ID. Multi-byte values are little-endian.
This page describes parsing. It doesn't permit any write; see [safety](../safety.md).

## Input report `0x01`: controls (EV-075)

| Bytes | Tuner name | HID usage | Notes |
|---|---|---|---|
| 1–2 | X | X `0x30` | Presumably steering; confirm on hardware |
| 3–4 | Y | Y `0x31` | |
| 5–6 | Z | Z `0x32` | |
| 7–8 | Throttle | Rx `0x33` | |
| 9–10 | Brake | Ry `0x34` | |
| 11–12 | Clutch | Rz `0x35` | |
| 13–14 | Slider | Slider `0x36` | |
| 15 | DPAD | Hat `0x39` | |
| 16–19 | buttons | Buttons 1–36 run from byte 16 to byte 20, bit 3 | |
| 21–22 | LP | none (constant field) | Presumably left analog paddle |
| 23–24 | RP | none (constant field) | Presumably right analog paddle |
| 38–39 | buttons | Button range starts at byte 37 | Shifter gears |
| 49–53 | buttons | none (constant field) | Rim controls |
| 54, 55, 56 | MAP, ERS, TC | none (constant field) | Presumably F1 rim dials |

The descriptor marks some of these bytes as constant, so ordinary game-controller APIs
won't show them. A monitor has to read the raw report. The PS5 variant's report is 48
bytes long and ends before byte 48 (EV-053), so check the length before reading.

### Button numbers

The Tuner numbers a button `byte * 8 + bit`. HID button 1 is therefore number 128.

| Numbers | Names, in order |
|---|---|
| 130, 131 | X, Y (separate flags) |
| 132–133 | GEAR_DOWN, GEAR_UP |
| 144–147 | GUIDE, VIEW, SHARE, MENU |
| 148–152 | T1 to T5 |
| 153–156 | B1 to B4 |
| 157–162 | D1−, D1+, D2−, D2+, D3−, D3+ |
| 163 | ENGINE |
| 305–312 | GEAR_1 to GEAR_7, GEAR_R |
| 313–314 | GEAR_PLUS, GEAR_MINUS |
| 392–397 | RS1−, RS1+, RS2−, RS2+, E1−, E1+ |
| 398–401 | LSB, RSB, LT, RT |
| 402–405 | A, B, X, Y |
| 406–415 | RADIO, N, PC, PL, OT, BB−, BB+, OK, DRS, TALK |
| 416–423 | UP1, DOWN1, LEFT1, RIGHT1, UP2, DOWN2, LEFT2, RIGHT2 |
| 424–427 | BBAL−, BBAL+, DIFF−, DIFF+ |
| 428–430 | F1_B1, BACK, SELECT |

The list is shared with other rims the app supports. Not every name exists on the Race rim.
Numbers 160 to 163 fall in byte 20, which the Tuner's button loop doesn't reach (it covers
bytes 16–19, 38–39 and 49–53). The descriptor does declare them, as HID buttons 33 to 36.

## Input report `0x67`: messages (EV-074)

Byte 1 is `0x81` on every message the Tuner reads. Byte 2 is the message type.

| Type | Meaning | Payload |
|---|---|---|
| `0x01` | Device state | Table below. The idle heartbeat is this message |
| `0x10` | Shift mode | Byte 3 |
| `0x30` | Pedals calibration mode | Byte 3 |
| `0xe0` | Profile page | Byte 3 slot, byte 4 page, data from byte 5 |

### Device state

| Bytes | Field | Idle capture | Basis |
|---|---|---|---|
| 3–4 | Base version, minor then major | `5c 01` = 1.92 | Inferred; the Tuner doesn't read it here |
| 14 | Wheel model | 1 | Tuner |
| 15, 16 | Left USB, right USB | 0, 1 | Tuner |
| 17 | Active profile slot | 0 | Tuner |
| 18–19 | Display version × 100 | `78 00` = 1.20 | Tuner; it uses this when UI state is 1 |
| 20, 21 | Back USB 1, 2 | 3, 3 | Tuner |
| 22 | UI state | 1 | Tuner |
| 23–24 | Pedals version, minor then major | `04 01` = 1.04 | Second unpacker in the app; matches archive |
| 25–26 | Shifter version, minor then major | `00 00` | Second unpacker in the app |
| 27, 28 | Back USB 3, 4 | 0, 0 | Tuner |

Bytes 7–8 (`03 01`) look like another version, 1.03, but nothing in the Tuner names them.
The second unpacker belongs to a different device class, so bytes 23–26 are inferred for
the Race. The rim version hasn't been located.

### Profile pages

| Page | Contents |
|---|---|
| 0 | Button mapping |
| 1 | Settings |
| 2 | Name, ASCII, ends at the first zero byte |
| 3 | F1 rim button mapping |
| 4 | Button lighting |

**Page 0.** Pairs of (input, input type) from byte 5 for RS1−, RS1+, RS2−, RS2+, EN1−,
EN1+, B1 to B6, T1 to T5, D1−, D1+, D2−, D2+, D3−, D3+. Then byte 51 LP and byte 52 RP
(both stored minus 128), and byte 53 ENGINE.

**Page 1.**

| Bytes | Field | Bytes | Field |
|---|---|---|---|
| 5–6 | Rotation angle × 10 | 36 | Chat mix |
| 7, 8 | Tuning, custom tuning | 37, 38 | Mic monitoring, mic mute |
| 9, 10 | Strength, custom strength | 39 | Tuner always writes 5; not read |
| 11, 12 | Spring, custom spring | 40 | EQ |
| 13, 14 | Dampening, custom dampening | 41, 42, 43 | Clutch, brake, throttle deadzone |
| 15 | Telemetry output style | 44, 45, 46 | Clutch, brake, throttle sensitivity |
| 16 | Telemetry RPM indicator | 49 | Clutch bite point |
| 17–34 | Three lights, 6 bytes each: R, G, B, brightness, effect, speed | 51, 52 | Screen brightness, dimming timeout |
| 34 | Second clutch deadzone; same byte as the third light's speed | 53 | Wheel deadzone |
| 35 | Game volume | 54 | Telemetry unit |

**Page 3.** Pairs from byte 5 for DRS, RADIO, N, PC, PL, OT, OK, BB−, BB+, TALK, MAP−,
MAP+, TC−, TC+, BBAL−, BBAL+, DIFF−, DIFF+, ERS−, ERS+. Then MAP, TC and ERS modes in
bytes 45, 46 and 47.

**Page 4.** Ten RGB colors from byte 5, then button brightness, button effect and RPM
brightness in bytes 35, 36 and 37.

## What the Tuner sends (EV-076)

Recorded so a capture can be recognized. OpenVelocity sends none of it.

| When | Bytes | Kind |
|---|---|---|
| On connect | `67 81 01` | Request device state |
| On connect | `67 81 10` | Request shift mode |
| On connect | `67 41 20 02` | **Not a read.** Sent by the app's shifter-update method with its "off" value; effect unknown |
| Overview page loads, or the active slot changes | `67 81 e0 <slot> <page>`, pages 0–4 | Request profile |
| Profiles page opens | `67 81 e0 <slot> 02`, slots 0–4 | Request slot names |

Request type `0x81` goes with reads. Types `0x41` and `0xfd` go with commands that change
state, including slot selection, reset and calibration.

## Versions and USB identity (EV-073, EV-077)

- The Tuner takes the base version from the USB device release number (`bcdDevice`), shown
  as hex. The wheel reports `0x0192`, so its installed base firmware is **1.92**. Windows
  exposes this without sending a report.
- Product IDs the Tuner looks for: `0x7077` (normal), `0x7092` (PS5), `0x7078` (boot mode)
  and `0x7093` (PS5 boot mode).
