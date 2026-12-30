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
