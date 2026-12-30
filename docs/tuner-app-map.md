# Tuner app map (W6)

Static IL reading of `VelocityOneTuner.dll` (dnfile/dncil); no run.

## Layers (type names)

- `VelocityOneTuner.Desktop.Device`: `RaceDevice`, managers `ConsoleManager`,
  `MotorManager`, `PedalsManager`, `ShiftDevice`, `WheelDevice`, KD3 devices,
  `DeviceManager`, `DeviceHelper`, `WriteCommand`, `DeviceState`.
- Contexts: `DeviceContext` (profiles: SaveProfile, RenameProfile, DeleteProfile,
  LoadProfiles, InsertProfile, SetEditingProfile), `FirmwareContext`
  (installed versions), `ConsoleViewModel` (LoadVersion, LatestVersion).
- UI: `VelocityOneTuner.Desktop.Pages.*` (ButtonMapping, ButtonsLighting,
  Audio, Console, F1*, Confirm, …) with matching ViewModels.

## RaceDevice command callers (IL call graph, MethodDef tokens)

| Command method | Called from |
|---|---|
| `ReadState`, `ReadShiftMode`, `ReadProfile`, `.ctor`, `Release`, `WriteShiftUpdate` | `Device.FindRaceDevice` (connect/read sequence) |
| `WriteProfile` | async state machines `<SendData>d__4`, `<WriteToSlot>d__11`, `<<-ctor>b__28_0>`; `ViewModel.<.ctor>b__28_1`; `Device.ReadProfile` chain calls ReadProfile variants |
| `ReadProfile` | `Device.<.ctor>b__25_0`, `ViewModel.<.ctor>b__28_1`, `ViewModel.<.ctor>b__2_0`, `Device.ReadProfile` |
| `CalibrateCenter` / `CalibrateCenterComplete` | `ViewModel.<.ctor>b__28_2`, `ViewModel.<.ctor>b__2_1` |
| `ResetDevice` | `ViewModel.<.ctor>b__28_1`, `ViewModel.<.ctor>b__2_0` |
| `SwitchShiftMode` | `ViewModel.<.ctor>b__3_0` |
| `CalibrateShift` | `ViewModel.<.ctor>b__3_2` |
| `CalibratePedals` | `ViewModel.<.ctor>b__2_0`, `ViewModel.<.ctor>b__2_2` |
| `ActiveProfile` | `ViewModel.ActiveSlot` |
| `SwitchBootMode`, `WriteComplete` | `<<UpdateFirmware>b__1>d.MoveNext` (firmware update state machine) |
| `WriteErase`, `WriteFirmware` | `<WriteFirmware>d__10.MoveNext` |
| `WriteUIPiece`, `WriteUIFlush`, `WriteUIBlock` | `<WriteRMD>d__13.MoveNext` |
| `WriteUIComplete` | `<<UpdateRMD>b__1>d.MoveNext` |
| `WriteShiftUpdate`, `WriteShiftFile` | `<WriteShift>d__11.MoveNext` |

Reading of the update flows: base firmware = SwitchBootMode → WriteErase →
WriteFirmware (blocks) → WriteComplete; RMD/UI = WriteUIPiece/Flush/Block →
WriteUIComplete; shifter = WriteShiftUpdate/WriteShiftFile. Each flow runs as
its own async state machine and sets `IsUpdating` around the boot-mode /
complete steps. `get_IsPS5`, `get_ReleaseNumber` are read by
`ViewModel.LoadVersion/LoadUIVersion/UpdateFirmware` and
`SetInstalledVersion`.

## Not found this pass

- Feature-report usage (0x05/0x06/0x07): no method name references "Feature";
  the HidApiWarpper layer was not decompiled here.
- UI page → button action bindings for the wheel controls.

## Live UI walk (owner-authorized, 2026-12-30; EV-135 to EV-137)

Device on, PC bus: only `VID_10F5&PID_7077` composite (MI_00 HID joystick + MI_01
media) — no other 10F5 PIDs on the bus. Home before connect: "Please connect
your Turtle Beach Race Simulation device to get started." After connect a
**Race** sidebar item appears; tabs (left to right, flanked by disabled LB/RB):
Overview, Profiles, K-Drive, Wheel, VCU, RMD, Audio, Lighting, Pedals, System,
Firmware. Header: "Editing: Untitled 1", "Device Memory: Slot 1". App Settings
page shows "Installed version" 1.1.13.0 before connect and 1.1.19.0 after
connect (the Store package itself stays 1.1.13.0).

Tab contents (UIA labels + screen text):

- **Overview** — live: Profile Slot 1, Wheel Rotation 900°, Clutch/Brake/Throttle
  Deadzone 0% / Sensitivity -50%, Firmware V1.92; K-Drive Strength 75 %/Track;
  RMD mode ROAD/SPORT/RACE (SPORT selected); bars WHEEL/CLUTCH/BRAKE/THROTTLE/H-BRAKE.
- **Profiles** — "My Profiles" (Create New Profile; card "Untitled 1"); "Race
  Onboard Memory" list of 7 slots (SLOT 1 "Untitled 1" PROFILE ACTIVE; SLOT 2+
  Empty).
- **K-Drive** — presets Track/Drift/Rally/Custom; rows Strength 75%,
  Centre Spring 50%, Damping 50% (Low/Medium/High/Custom each).
- **Wheel** — Buttons list RS1-, RS1+, RS2-, RS2+, E1-, E1+; Paddle Axis
  LP — CLUTCH, RP — HANDBRAKE; sliders Wheel Deadzone 0%, Wheel Rotation 900°,
  Clutch Bite Point 100%; wheel image with labels.
- **VCU** — Buttons: T1..T5 (—), D1-/D1+ → PROF SLOT -/+, D2-/D2+ → KDRIVE -/+,
  D3- → VOL -; VCU image (label "TB-VCU-01"): T1 toggle, POWER "ENGINE START"
  button, K-DRIVE "STOP" button, D1–D3 dials, B1–B4 push buttons, T2–T5 toggles.
- **RMD** — Telemetry Output Style Road/Sport/Race; Telemetry RPM Indicator
  Left to Right / Right to Left / Outside in / Inside Out / Off; Units MPH/KM/H;
  Extended Telemetry Output (Launch Now button, launch-at-startup checkbox);
  telemetry preview gauges.
- **Audio** — Game Volume 5 (0–10), Mic Monitoring 0 (0–8), Mic Mute; EQ
  Superhuman Hearing, Signature Sound / Bass Boost / Bass/treble Boost / Voice Boost.
- **Lighting** — colour presets (#C8C800 … #C86400), recently used
  (#95C11F, #FFED00, #E30613, #009FE3), Brightness 100 %, effect
  Static / Breathing / Color Cycle.
- **Pedals** — four slider + Low/Medium/High/Custom groups.
- **System** — Calibrate Wheel Center Point (button; text says the wheel
  reboots after calibrating); Screen Brightness 1 (0–10); Screen Dimming
  Timeout 0 (0, ALWAYS, 10); Reset to Factory Defaults (erases profiles).
- **Firmware** — "Firmware Update Guide": set input mode via RMD Platform;
  Part One updates system module firmware (~5 min); Part Two updates the RMD
  GUI (~20 min); warnings about not disconnecting/powering down; Continue button.

Live HID capture during the walk (local file, 100 frames, ~187 s):
86× report 0x67 + 14× report 0x01. The idle beats are byte-identical to
EV-062; the Tuner's read requests produce distinctive 0x67 responses with
`81 e0 <slot> <page>` echo:

- slot 0 page 1: `67 81 e0 00 01 84 03 03 64 03 64 03 00 03 00 02 00 7d 05 00 0c 02 …`
- slot 0 page 2: `67 81 e0 00 02` + ASCII `Untitled 1`
- slot 0 pages 3, 4: zeros; slot 0 page 0: `67 81 e0 00 00 …`
- then slots 1–4 page 2: all zeros (empty slots), and a re-read of slot 0
  page 1 at t≈149 s. Slot index is 0-based (UI "Slot 1" = index 0).
- 0x01 reports appear only in bursts: `01 9e 02 00 80 …`, values wiggling
  0x029c–0x02a3 at t≈158 s (12 frames in 0.2 s) plus single frames at 33 s and
  124 s.
