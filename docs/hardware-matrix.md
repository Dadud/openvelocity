# Hardware matrix — VelocityOne Race (PC/Xbox)

Confidence levels: **verified** (reproducible by command) / **observed** (seen once in an
artifact) / **inferred** (interpretation) / **unknown**. Evidence IDs refer to
`docs/evidence.tsv`. Hashes live in the archive MANIFEST.txt; nothing vendor-provided is
committed here.

Public projects touching this wheel (kernel pidff support, the SimRig Linux app,
Multi-Shift drivers) are surveyed in [`related-work.md`](related-work.md).

| Subsystem | Evidence | Confidence | Unknown / next |
|---|---|---|---|
| **USB identity** | VID 10F5 PID 7077 composite: MI_00 HID game controller (GenericDesktop/Joystick 0x04), MI_01 USB audio. Live PnP + live HID caps: input 57 B, output 64 B, feature 5 B; 142 input idx / 74 output idx / 22 feature idx (EV-016, EV-027). Device release `0x0192`, so installed base firmware is 1.92 (EV-073). The Tuner treats PID 7078 as boot mode (EV-077) | verified; boot PID observed in static code only | raw report descriptor bytes (not user-retrievable, EV-029); live confirmation of the boot-mode identity |
| **Base / "System Firmware"** | Image v1.92 marker (`192`, EV-018), 451,096 B, sha256 in MANIFEST. Starts with RISC-V JAL trampoline → +0x3004 (EV-002). `CH58x_BLE_LIB_V1.8` string at 0x27B3C (EV-008). Entropy 7.07 total. PS5 twin differs (EV-012). The same image also carries an ARM container that holds the USB identity strings, both HID descriptor copies and the USB device stack, which points to it being the USB-facing application processor (EV-064, EV-070 to EV-072) | platform family: inferred; decode/values: verified | exact SoC (CH58x sub-model) and the ARM part, how the RISC-V (BLE) and ARM (USB) code split work, which processor owns motor control, device-side auth |
| **Rim** | Image v1.02 marker, 51,172 B. JAL → +0x462E (EV-003). `CH32V20x_BLE_LIB_V1.1` (EV-009). Head-4KB entropy 0.37 → sparse/NOP region after trampoline (EV-021) | family: inferred; decode: verified | exact MCU, rim↔base link physical layer |
| **Pedals** | Image v1.04 marker, 64,100 B. ARM Cortex-M vector table: SP 0x20006460, reset 0x08010304, base hypothesis 0x08010000 (EV-006). PS5 build byte-identical to PC (EV-011) | vectors: verified; base: sector-aligned inference | exact MCU, sensor/calibration storage, bootloader |
| **Shifter** | Image v1.11 marker, 39,428 B. ARM Cortex-M: SP 0x200051D0, reset 0x080147D0, base hypothesis 0x08014000 (EV-007) | vectors: verified; base: inference | physical target of this image (shifter module vs. other board) |
| **RMD display** | DGUS-II signature `\x14"DGUS_2"` on 14ShowFile.bin (56,416 B, EV-014). 22_Config.bin 131,076 B, entropy 0.10 (sparse, EV-013). Post-signature 4-byte-periodic records with VP-like words 0x4000–0x7FFF (EV-021). UI version marker `120` (EV-017) | signature/values: verified; record grammar: unconfirmed; VP map: unknown | exact DWIN panel model, VP/SP map, resource packing, update transfer behavior |
| **F1 add-on rim** | Image v1.00 marker, 60,488 B, JAL → +0x5770 (EV-004), CH32V20x strings (EV-009) | family: inferred; decode: verified | exact hardware; compatibility with PC/Xbox base |
| **Update channel** | HidApiWarpper.dll P/Invoke imports the full hidapi surface — write/read/read_timeout **and send/get_feature_report** (EV-015/EV-023). No DFU interface in normal mode. Tuner xref shows `SelectFirmware` local-`*.bin` dialog exists (EV-020) | observed | flash-mode entry sequence, transaction framing, per-component routing, which report types (output vs feature) carry transactions |
| **Console auth** | No evidence examined | unknown | out of scope per roadmap (never bypass) |
| **PS5 / KD3** | Separate payload families in the archive; PS5 base differs from PC (EV-012); KD3 base is a different product (build string "Nov 20 2020", lib v2.12, EV-010) | observed | not treated as flash candidates |

## Explicit non-claims

- Library strings do not identify the exact chip; CH58x/CH32V20x are family-level hints.
- ARM load bases are sector-aligned hypotheses; only SP/reset values are verified.
- Host-side MD5 sidecars prove archive integrity, not device-side acceptance of images.
- Archive payloads are not chip readbacks; bootloader/calibration/identity regions may be
  absent from these images.
