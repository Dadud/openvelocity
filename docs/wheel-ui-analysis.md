# Native wheel firmware and RMD analysis

Scope: the archived PC/Xbox Race base, detachable rim, and two RMD UI resources. The PS5 UI is a comparison only. The update files are not chip readbacks. Analysis is offline; no reports, updates, or device changes were made.

## Native base and rim

Ghidra 12.2 and Temurin 25 ran against SHA-256-checked private copies. The importer used raw, zero-based `RISCV:LE:32:default`. Zero-based addresses outside an explicitly relocated region are file offsets, not claimed MCU flash addresses. Pseudocode, function indexes, project databases, and headless logs remain gitignored under `generated/firmware-decompile-startup/{base,rim}/`. The initial pass and assembly fallback for the four unsuccessful functions are in `generated/firmware-decompile-rv32/`. The launch and export scripts are in `generated/native-tools/`. The pseudocode is approximate and not buildable source.

| Image | Entry | Second entry confirmed from startup instructions | Discovered functions | C-like output | Failed |
|---|---:|---|---:|---:|---:|
| Base | file `0x3004` | RAM `0x1ffffd8a`, backed by file `0x0d8e` | 956 | 952 | 4 |
| Rim | file `0x462e` | file `0x3ab4` | 129 | 129 | 0 |

The first pass without the `mret` handoffs found 905 base and 98 rim functions. The base startup copies `0x2adc` bytes from file `0x0004` to `0x1ffff000`, copies a second initialization range starting at file `0x2832c`, clears another RAM range, and transfers via `mepc`/`mret`. The rim startup copies initialized data, clears memory, calls a helper at file offset `0x44b2`, then transfers via `mepc`/`mret`. Seeding both transfer destinations avoids relying on a decompiler to follow a CSR-derived control-flow edge. The resulting entry bodies reference separate initialization routines rather than one monolithic reset function.

In the rim, file offset `0x3f5e` contains two repeated wrap-adjustment patterns around helper calls with different peripheral-looking addresses. This is an input-side lead, not proof of a particular encoder model or which signal it serves. The rim and base also contain different WCH BLE family/version strings; library presence does not prove the active link or the exact MCU.

### USB descriptor found inside the base image

On the archived base image, file `0x67238` looks like a USB device descriptor for `10f5:7077` (its version field is archive metadata, not the live version). A valid 225-byte composite configuration at `0x6780d` describes HID plus USB audio. Its HID descriptor declares 1,475 report-descriptor bytes. The **exact 1,475 bytes immediately preceding that configuration**, file `[0x6724a,0x6780d)`, parse cleanly as HID, including a Generic Desktop / Joystick root. This yields the same input IDs and maximum collection buffer sizes as the independently observed Windows profile (EV-027/031). This is strong evidence that the base handles host-facing USB and contains the Race report layout; it does not identify the motor-control processor.

| Report | Input bytes | Output bytes | Usage evidence |
|---|---:|---:|---|
| `0x01` | 57 | 18 | Input: seven 16-bit Generic Desktop fields, hat usages, button ranges, and constant fields. Output is a separate report. |
| `0x02` | 3 | 14 | PID force-feedback usage page. |
| `0x24` | 32 | 64 | Nonstandard page `0x01ff`; command meaning unknown. |
| `0x67` | 55 | 63 | Nonstandard page `0x01ff`; command meaning unknown. |

Lengths are computed by summing `Report Size × Report Count` for each main item, rounding up, and adding the report ID byte. Output IDs beyond the rows above also exist. Feature IDs `0x05`, `0x06`, and `0x07` are 4, 5, and 5 bytes respectively. Physical labels such as steering, clutch, or brake and the proprietary payload meanings have not been verified. SHA-256 of the descriptor slice: `7e278ea39645190f1c3440efb81cd614ac9f7a0034380ba6d16e0e027f17ba82`.

### Native limits

Counts are the result of this static analysis configuration, not a proven function census. Generic RISC-V can decode data as code; some returned pseudocode has unresolved-instruction or overlapping-symbol warnings. Four base entries (`0x5f52a`, `0x5f5a8`, `0x5f8f0`, `0x5f9f8`) failed; the first-pass assembly listings are not yet verified as real code. There is no reliable full call graph, complete hardware map, or proof of what runs the motor-control loop. Any separate motor controller's code is not identified in this archive.

## RMD UI 1.20

DWIN's [T5L DGUS II guide](https://ecdn6.globalso.com/upload/p/1355/source/2024-07/T5L_DGUSII-Application-Development-Guide-V2.9-0701.pdf), chapters 3.3.2.4 and 7, documents the role of file 22 (variable initialization) and file 14 (32-byte display-control instructions). These are resources interpreted by the display; neither is a dump of the panel's executable firmware. The guide corroborates the `0x5a`, type, SP, description length, and VP fields. It does not establish the vendor's exact panel model or every field in its compact directory.

Run the original project parser against local archive files:

```sh
python -m openvelocity.dgus_catalog /path/to/14ShowFile.bin /path/to/22_Config.bin
```

| Resource map | PC/Xbox | PS5 comparison |
|---|---:|---:|
| Contiguous directory groups (candidate pages) | 58 | 57 |
| 32-byte controls with `0x5a` marker | 1,236 | 1,086 |
| Variable icons (`0x00`) | 1,110 | 969 |
| Numeric data (`0x10`) | 43 | 41 |
| Text (`0x11`) | 79 | 73 |
| Other type IDs (`0x02`, `0x04`, `0x05`) | 4 | 3 |
| Nonzero initialized user-variable words | 520 | 457 |

The compact directory count is BE at file `0x08`; its four-byte entries start at `0x10` and give a count and a BE byte offset to a consecutive group of controls. This structures the complete control-record span at file `0x4000` onward. The gap before that span and nonempty tail after it are deliberately left uninterpreted. File 22 words are cataloged only across the documented user-variable window; the observed four-byte trailer is left uninterpreted. `generated/firmware-ui/` contains both full catalogs with per-control offsets and pointers. Those catalogs are not pixel-perfect reconstructions: asset libraries, page names, and the live meanings of telemetry variables remain unverified.
