# Firmware map — archive payloads and inspection results

Generated from the archive via `openvelocity manifest json` / `inspect` (see
`generated/inventory.json`, `generated/inspection.json`). Component naming follows the
Tuner app's own progress strings; payload→component targeting is **inferred** until USB
capture confirms routing.

Versions render from plain-text markers; 3-digit numerics render as `M.mm`
(`192` → 1.92). Rendering rule is inferred, not vendor-documented.

## PC/Xbox VelocityOne Race

Static literal references are observed at method level, not proof of runtime routing.
The token-keyed rerun (EV-030) separates the Race base/shifter references in
`RaceFirmwareViewModel2::UpdateFirmware` from the Race pedals reference in
`PedalsViewModel::DownloadFirmware`. The two KD3 view models also reference the Race
pedals filename; that does **not** establish interchangeability. Race RMD references
both display files in `RaceFirmwareViewModel2::UpdateRMD`.

| Component | Payload | Bytes | Ver marker → rendered | Inspected as | Sidecar |
|---|---|---|---|---|---|
| base_system (UpdateFirmware) | `VelocityOneTuner_Firmware.bin` | 451,096 | `192` → 1.92 | RISC-V JAL → +0x3004; entropy 7.07; CH58x lib v1.8 @0x27B3C; "Firmware Revision" @0x27A5C | ✅ MD5 (method `LoadFirmwareMD5`) |
| rim (`Update`) | `VelocityOneTuner_Wheel_Firmware.bin` | 51,172 | `102` → 1.02 | RISC-V JAL → +0x462E; head-4KB entropy 0.37; CH32V20x lib v1.1 | none on CDN |
| pedals (PedalsViewModel::DownloadFirmware, EV-030) | `VelocityOneTuner_Pedals_Firmware.bin` | 64,100 | `104` → 1.04 | Cortex-M vectors SP 0x20006460, reset 0x08010304, base≈0x08010000 | ✅ MD5 |
| shifter (UpdateFirmware) | `VelocityOneTuner_Shift_Firmware.bin` | 39,428 | `111` → 1.11 | Cortex-M vectors SP 0x200051D0, reset 0x080147D0, base 0x08010000 (EV-121) | ✅ MD5 |
| rmd_display_ui (`UpdateRMD`) | `14ShowFile.bin` | 56,416 | — (marker: UI_Version `120` → 1.20, method `LoadUIVersion`) | DGUS-II; compact directory and 32-byte records decoded in [wheel/UI analysis](wheel-ui-analysis.md) | none on CDN |
| rmd_display_ui (`UpdateRMD`) | `22_Config.bin` | 131,076 | — | 128 KiB+4 sparse config (entropy 0.10) | ✅ MD5 |
| f1_addon | `tb_v1_f1_pan_firmware.bin` | 60,488 | `100` → 1.00 | RISC-V JAL → +0x5770; CH32V20x lib v1.1 | none on CDN |
| companion_app | — | — | `Race_Connect_Version` = `19` | no payload archived (92 MB `Race Connect.exe` URL exists on CDN; not fetched) | — |

## PS5 variant (comparison only — never cross-flash)

| File | Bytes | Marker | vs PC twin |
|---|---|---|---|
| `ps5__VelocityOneTuner_Firmware.bin` | 451,096 | `014` | **differs**: first diff @108, 341,514 bytes differ, 24.29% similar |
| `ps5__VelocityOneTuner_Wheel_Firmware.bin` | 51,224 | — | differs (size 52-byte delta) |
| `ps5__VelocityOneTuner_Pedals_Firmware.bin` | 64,100 | — | **byte-identical** to PC pedals (verified) |
| `ps5__VelocityOneTuner_Shift_Firmware.bin` | 29,336 | — | differs |
| `ps5__14ShowFile.bin` | 51,584 | (UI `103`) | differs |
| `ps5__22_Config.bin` | 131,076 | — | differs |
| F1 add-on | — | — | absent from ps5/ (404) |

## KD3 product (separate product sharing the CDN — not the Race)

`KD3_Base_Firmware.bin` 421,928 B (JAL → +0x2A7C, CH58x lib v2.12, build "Nov 20 2020",
v1.12), `KD3_Wheel_Firmware.bin` 50,524 (CH32V20x, v1.00), `KD3_Pedals_Firmware.bin`
24,188 (Cortex-M, same SP/reset values as Race pedals — same PCB family, v1.10),
`KD3_PIC_1/2.bin` (PIC MCU pair, MD5 sidecars ✓), `KD3_PIC_Version` 1.00.

## Known CDN absences (probed 2026-12-29)

`VelocityOneTuner_Console_Firmware.bin`, `VelocityOneTuner_UI.bin`, `VelocityOneTuner_UI_MD5.bin`,
`14ShowFile_MD5.bin`, `13TouchFile.bin`, `ps5/tb_v1_f1_pan_firmware.bin`, `KD3_14ShowFile.bin` — all 404.
