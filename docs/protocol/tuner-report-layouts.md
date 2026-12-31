# Report layouts read from the stock Tuner

How the stock Windows Tuner (`VelocityOneTuner.dll`, SHA-256 `987a51c9…02fc`, app 1.1.13.0)
unpacks what the wheel sends. This is static analysis of the app, checked where possible
against the archived HID descriptor (EV-035, EV-056) and the idle capture (EV-062). **No
Tuner exchange has been captured yet**, so treat names as the Tuner's, not as tested behavior,
unless they are listed under [Confirmed on hardware](#confirmed-on-hardware).

Byte offsets include the report ID: byte 0 is the ID. Multi-byte values are little-endian.
This page describes parsing. It doesn't permit any write; see [safety](../safety.md).

## Input report `0x01`: controls (EV-075)

| Bytes | Tuner name | HID usage | Notes |
|---|---|---|---|
| 1–2 | X | X `0x30` | Steering, confirmed. Left is negative |
| 3–4 | Y | Y `0x31` | |
| 5–6 | Z | Z `0x32` | Follows the right analog paddle |
| 7–8 | Throttle | Rx `0x33` | Confirmed. 0 at rest |
| 9–10 | Brake | Ry `0x34` | Confirmed. 0 at rest |
| 11–12 | Clutch | Rz `0x35` | Confirmed. 0 at rest. Also follows the left analog paddle |
| 13–14 | Slider | Slider `0x36` | |
| 15 | DPAD | Hat `0x39` | |
| 16–19 | buttons | Buttons 1–36 run from byte 16 to byte 20, bit 3 | |
| 21–22 | LP | none (constant field) | Left analog paddle, confirmed |
| 23–24 | RP | none (constant field) | Right analog paddle, confirmed |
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

### Confirmed on hardware

An owner session on 2026-12-30 recorded each control with the PC/Xbox wheel in normal mode,
listening only (EV-079 to EV-082). Base 1.92, display 1.20.

- **Axes:** steering, throttle, brake, clutch and both analog paddles, over their full range
  except steering, which was turned about a quarter turn each way.
- **Shift paddles:** left is GEAR_DOWN (132), right is GEAR_UP (133).
- **Buttons:** D-pad, A, B, X, Y, VIEW, MENU, LT, RT, BACK, SELECT.
- **Control panel and back of the rim:** LSB, RSB (back of the rim), B1–B4, T1–T5 (control
  panel) and SHARE each registered alone when
  pressed in turn. The owner accepted these names as a set;
  they were not matched to printed labels one by one. On the control panel, T is toggle, D is
  dial and B is button, per the owner. T1–T5 last about 20 ms, because stock's main program shortens them (EV-199).
- **Direction pairs:** RS1, RS2 and E1, both directions. The owner checked the names overall,
  not each direction in writing.
- **Reported twice:** A, B, X, Y (128–131 and 402–405), LSB, RSB, LT, RT (134–137 and 398–401), and RS1,
  RS2, E1 (138–143 and 392–397). The D-pad sets the hat and 416–419.
- **Paddles share game axes:** the left analog paddle also drives the clutch field and the
  right one drives Z. This may depend on the wheel's paddle setting.
- **Reports arrive only on change.** An idle wheel sends just the status message.
- **Settings changed on the wheel arrive unasked.** A dial turned one click and back sent
  profile pages 1 and 0 twice, with only byte 35 (game volume) changing. It set no
  button bit. That was D3 (EV-089, EV-090).
- **Panel dials act on the wheel, not as game buttons, in the owner's setup:** D1 changes the
  profile slot, D2 is assigned to K-Drive with no visible effect, D3 changes game volume.
- **K-Drive button:** a short tap sends nothing; holding it turned the wheel off (EV-089, EV-091).
  It is separate from the power button (EV-092).
- **Profile slot changes arrive unasked too.** The status message carried the new slot at
  once, followed by that slot's pages 1 and 0 (EV-087).
- **Power button:** a short press sends nothing and does nothing on the wheel (EV-085).
- **T1** is the covered switch at the top left of the panel. It is labeled T1 and reports as T1 (EV-086, EV-087). The two round buttons beside it
  (the owner names a power and a K-Drive button on the panel) can't be remapped in the
  wheel's own menu (EV-084).

Not tested: GUIDE, D1–D3 as game buttons, ENGINE, the MAP, ERS and TC dials, the
shifter gears, Y, Slider, and the names from RADIO to TALK, UP2 to RIGHT2 and BBAL to F1_B1.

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

The input type is `Latched` or `Pulse` (Tuner `InputTypeEnum`), so the stock firmware appears
to latch these inputs on the wheel. The list has no D-pad, SELECT, BACK or E2 entry (EV-083).

Mapping codes follow the order of the labels on the wheel's own mapping screen (EV-090):
0 no mapping, 1–4 A B X Y, 5–6 gear up and down, 7–10 LSB RSB LT RT, 11–13 VIEW MENU SHARE,
14–17 up down left right, 18–19 volume +/−, 20–21 chat mix +/−, 22 mic on/off, 23–24 mic
monitoring +/−, 25–26 EQ mode +/−, 27–28 profile slot +/−, 29–30 K-Drive +/−, 31 live dash,
32 game button. Only 18, 19 and 27–30 have been seen; the rest are inferred.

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

Request type `0x81` goes with reads. Types `0x41` and `0xfd` go with commands that change state, including slot selection, reset and calibration.

### Complete command table (EV-101, EV-102)

Extracted statically from the Tuner's `RaceDevice` command builders (MethodDefs
0x060009d4–0x060009eb). `<slot>`/`<page>`/`<mode>` are method arguments; lengths are
exact. `0x060009d3` sends a report of the given length; `0x060009d2` sends raw bytes;
`0x060009ca(1)` precedes the two boot-mode commands (an unlock, itself unidentified).

| Command (Tuner method) | Bytes |
|---|---|
| ReadState (`0x9d5`) | `67 81 01` |
| ReadShiftMode (`0x9da`) | `67 81 10` |
| ReadProfile page (`0x9d8`, looped over 5 pages by `0x9d7`) | `67 81 e0 <slot> <page>` |
| **WriteProfile** (`0x9d9`) | `67 41 e0 <slot> <page> <data…>` (data = the full page) |
| **Select slot** (`ActiveProfile`, `0x9db`) | `67 41 0e <slot>` |
| **Calibrate center start** (`0x9dc`) | `67 fd 01` |
| **Calibrate center complete** (`0x9dd`) | `67 fd 02` |
| **Reset device** (`0x9de`) | `67 41 0f` |
| **Switch shift mode** (`0x9df`) | `67 41 10 <mode>` |
| **Calibrate shift** (`0x9e0`) | `67 41 11 <mode>` |
| **Calibrate pedals** (`0x9e1`) | `67 41 30 <a1> <a2> <a3> <a4>` |
| **WriteShiftUpdate** (`0x9e3`) | `67 41 20 <01 on true, 02 on false>` — the connect-time command |
| **Switch boot mode** (`0x9e2`) | unlock, then `67 64` |
| Shifter file block (`0x9e4`) | 60 bytes: `67 41 21 <file id> <data…>` (data offset = `arg2 × arg3`) |
| Erase (`0x9e5`, boot mode) | `00 01 01 <tag>` |
| Firmware block (`0x9e6`, boot mode) | 64 bytes: `01 <tag> 38 <offset u16 LE> <56 data bytes>` |
| Finish (`0x9e7`, boot mode) | unlock, then `00 01 01 <tag>` |
| **UI piece** (`0x9e8`) | 64 bytes: `24 <len+6> 5a a5 <len+3> 82 <addr hi> <addr lo> <data…>` — a raw DGUS register write |
| UI flush (`0x9e9`) | 20-byte template `24 12 5a a5 0f 82 00 aa 5a 02 …` with the address at bytes 10–11 |
| UI complete (`0x9eb`) | `24 0a 5a a5 07 82 00 04 55 aa 5a a5` |

Static evidence of the exact bytes; reply semantics and timing still need a live
capture before anything here powers a write (decision 0003).

## Versions and USB identity (EV-073, EV-077)

- The Tuner takes the base version from the USB device release number (`bcdDevice`), shown
  as hex. The wheel reports `0x0192`, so its installed base firmware is **1.92**. Windows
  exposes this without sending a report.
- Product IDs the Tuner looks for: `0x7077` (normal), `0x7092` (PS5), `0x7078` (boot mode)
  and `0x7093` (PS5 boot mode).

## Live D1/POWER/K-DRIVE session (EV-144)

Owner turned D1/D2/D3 one detent each way and pressed POWER and K-DRIVE while a
passive HID capture ran (generated/captures/panel-dials-power-2.jsonl, local):

- **D1** one detent changed the active profile slot 0 -> 1: the heartbeat's
  **byte 17** changed 0x00 -> 0x01 for the until-back detent; the Tuner (open)
  re-read the slot pages (`67 81 e0 01 <page>`), and on the return detent re-read
  `67 81 e0 00 <page>`. Slot-1 pages differ from slot 0 (page1
  `84 03 00 19 03 50 01 32 01 32 01 00 c8 c8 00 64 …`; page3 `2d 00` ×10).
- **D2, D3, POWER, K-DRIVE**: no report 0x01 frame and no heartbeat change
  appeared during the session (all 100 frames were 0x67; heartbeats byte-identical
  apart from the slot byte). They are invisible to these two HID reports.

So the profile-slot field is heartbeat byte 17 (index from report ID). Dials and
POWER/K-DRIVE act device-side only.

Operator note (EV-146): the second slot-flip pair at t~119 s in
panel-dials-power-3 was the owner re-running the whole sequence ~1 minute
later. So D1 is the slot dial; D2 does not touch the slot; D2/D3/POWER/K-DRIVE
remain invisible to report 0x01 and 0x67.
