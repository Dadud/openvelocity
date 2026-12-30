# Native wheel firmware and RMD analysis

Scope: the archived PC/Xbox Race base, detachable rim, and two RMD UI resources. The PS5 UI is a comparison only. The update files are not chip readbacks. Analysis is offline; no reports, updates, or device changes were made.

## Native base and rim

Ghidra 12.2 and Temurin 25 ran against SHA-256-checked private copies. The importer used raw, zero-based `RISCV:LE:32:default`. Zero-based addresses outside an explicitly relocated region are file offsets, not claimed MCU flash addresses. Pseudocode, function indexes, project databases, and headless logs remain gitignored under `generated/firmware-decompile-startup/{base,rim}/`. The initial pass and assembly fallback for the four unsuccessful functions are in `generated/firmware-decompile-rv32/`. The launch and export scripts are in `generated/native-tools/`. The pseudocode is approximate and not buildable source.

| Image | Entry | Second entry confirmed from startup instructions | Discovered functions | C-like output | Failed |
|---|---:|---|---:|---:|---:|
| Base | file `0x3004` | RAM `0x1ffffd8a`, backed by file `0x0d8e` | 956 | 952 | 4 |
| Rim | file `0x462e` | file `0x3ab4` | 129 | 129 | 0 |

The first pass without the `mret` handoffs found 905 base and 98 rim functions. The base startup copies `0x2adc` bytes from file `0x0004` to `0x1ffff000`, copies a second initialization range starting at file `0x2832c`, clears another RAM range, and transfers via `mepc`/`mret`. The rim startup copies initialized data, clears memory, calls a helper at file offset `0x44b2`, then transfers via `mepc`/`mret`. Seeding both transfer destinations avoids relying on a decompiler to follow a CSR-derived control-flow edge. The resulting entry bodies reference separate initialization routines rather than one monolithic reset function.

### Rim: two timer counters and a decompiler correction

The generic RISC-V decompiler rendered the helper at file `0x5888` as empty. Its first halfword is `0x314a`: [QingKe Xwchc](https://github.com/openwch/ch32_application_notes/blob/main/zh/AN03003) decodes it as **unsigned halfword load `a0 ← [a0 + 0x24]`**, followed by a return. Generic Capstone interpreted the same word as a floating-point stack load. The [binutils encoding proposal and fixture vectors](https://sourceware.org/pipermail/binutils/2026-December/153501.html) corroborate the decoding. Eight instructions in the statically decoded `0x3f5e` body match this vendor extension; do not trust the generic floating-point or `extraout_fa*` pseudocode there.

Calls at file `0x3f76` and `0x3fcc` pass `0x40000400` and `0x40000800` to that helper. In the [WCH CH32V20x register definitions](https://github.com/openwch/ch32v20x/blob/b375bbbc7dfe8642d6fb7c17e6d3207ee1c3c9c1/EVT/EXAM/SRC/Peripheral/inc/ch32v20x.h), those bases are TIM3 and TIM4, and register `+0x24` is `CNT`. The caller takes a delta from each previous sample, wraps differences across 4,800 by adding or subtracting 9,600, and accumulates the adjusted deltas separately. This establishes counter tracking under the family register map, not what physical inputs drive either timer. The base and rim library strings still do not prove the exact MCU or active inter-board link.

The original SLEIGH overlay in `tools/native-analysis/` creates a separate `RISCV:LE:32:QingKe-xwchc` language for this rim. Eight synthetic vectors verified the instruction names and one- or two-byte memory p-code. With the same two entry seeds, this configuration discovered and decompiled 180 functions (versus 129 with the generic setup); it also uses an integer ABI, so the count change is not an ISA-only comparison or a proven census. Results are private under `generated/firmware-decompile-qingke/rim/`.

The corrected `0x3f5e` body shows that after every 11 calls, the code writes the low bytes of the two accumulated differences since the last snapshot to RAM `0x200002f0` and `0x200002f1`, then updates the snapshots and resets its call counter. A text scan of the corrected output found these direct writes but no named direct reads; that does not rule out pointer-based consumers or undiscovered functions. The physical signals, sample period, and downstream packet mapping are not established. Ghidra records exact stores at file `0x4036` / `0x4048`, no direct readers, and a call at `0xb462` outside any recovered function. Independent instruction decoding shows the zero case falls straight through to the timer call; a nonzero case branches to two state clears and then jumps back to the same call. The previous “only when zero” interpretation is superseded by EV-047.

### Rim: link address and input selector

The rim update image has a corroborated link base of `0x8000`. At file `0xb30e`, the code forms absolute table address `0x1245c`. At file `0xa45c` there are twelve little-endian absolute targets, all of which resolve into valid cases near file `0xb31e`–`0xb48a` after subtracting `0x8000`. Independently, the startup PC-relative arithmetic at file `0x4646..0x464a` resolves the initialized RAM destination to `0x20000000` at that same base, with `gp = 0x20000af8`. This supports the link address, not a full flash layout or device-write target.

The table maps four inverted GPIO samples into a selector/status byte stored at RAM `0x200002eb`. For nibble values 1–12 the case results are `0, 2, 1, 4, 8, 3, 8, 6, 7, 8, 8, 5`; the range check defaults other values to 8. That status byte is part of the four-byte condition that selects whether two state fields are cleared before the timer call. The physical meaning of each position remains unknown.

A Ghidra pass imported at `0x8000` emitted 234/234 bodies with the same QingKe language and startup seeds, versus 180/180 at zero. The automatic pass did not recover the sampler, but `tools/native-analysis/RecoverRimSampler.java` supplied the nine distinct switch targets and recovered a 1,136-byte candidate routine at linked `0x1304a`. It averages two streams of 30 unsigned halfwords at RAM `0x20002830` and `0x20002832` with a `0x14`-byte step, writing to `0x200002ee` and `0x200002ec`, respectively. A separate init routine configures ADC1 ranks 1/2 for channels 9/12 and requests DMA1 channel 1 from ADC1 `RDATAR` to `0x20002830`, count 60. The DMA helper at file `0x3d8e` actually sets memory increment, halfword source and destination widths, and circular mode (corroborated by [WCH DMA definitions](https://github.com/openwch/ch32v20x/blob/b375bbbc7dfe8642d6fb7c17e6d3207ee1c3c9c1/EVT/EXAM/SRC/Peripheral/inc/ch32v20x_dma.h)). If that configuration is active, its contiguous range ends at `0x200028a8` exclusive. The averaging loops independently contain literal `0x14` multipliers; the final pair lands at `0x20002a74/76`, and only six of 30 pairs fit the configured transfer. The sampler cannot be explained as a simple deinterleave of that DMA window. A subsequent reconfiguration, alternate writer, or alternate runtime path has not been identified (EV-049). No direct reads of the timer delta bytes were recovered. Results are ignored under `generated/firmware-decompile-rebased/rim/`; the exporter’s historical `file-relative` label in the pseudocode is wrong for this run: addresses there are linked. Subtract `0x8000` only for addresses inside the file-backed image. See EV-045.

### Rim: input sampling before the timer call

The block beginning at file `0xb04a` calls a register-saving prologue, fixes `s0` to `0x200002e4` at `0xb060..0xb064`, and repeatedly calls helper `0x4cc8`. The helper returns whether any masked bit is set in the word at peripheral base `+8`. The WCH CH32V20x family header identifies the word as GPIO `INDR` and the initial `0x40011000` base as GPIOC. The first sample uses mask `0x0400` (PC10 under that map), inverts the result, and inserts it into bit 0 of the halfword at `0x200002e8`. The later zero check at `0xb452..0xb460` reads RAM `0x200002e8..0x200002eb`, which includes sampled input bits. The two counter delta bytes are nearby at `0x200002f0..0x200002f1`; a report layout, exact MCU and physical control labels remain unverified (EV-043).

### USB descriptor found inside the base image

On the archived base image, file `0x67238` looks like a USB device descriptor for `10f5:7077` (its version field is archive metadata, not the live version). A valid 225-byte composite configuration at `0x6780d` describes HID plus USB audio. Its HID descriptor declares 1,475 report-descriptor bytes. The **exact 1,475 bytes immediately preceding that configuration**, file `[0x6724a,0x6780d)`, parse cleanly as HID, including a Generic Desktop / Joystick root. This yields the same input IDs and maximum collection buffer sizes as the independently observed Windows profile (EV-027/031). This is strong evidence that the base handles host-facing USB and contains the Race report layout; it does not identify the motor-control processor.

| Report | Input bytes | Output bytes | Usage evidence |
|---|---:|---:|---|
| `0x01` | 57 | 18 | Input: seven 16-bit Generic Desktop fields, hat usages, button ranges, and constant fields. Output is a separate report. |
| `0x02` | 3 | 14 | PID force-feedback usage page. |
| `0x24` | 32 | 64 | Nonstandard page `0x01ff`; command meaning unknown. |
| `0x67` | 55 | 63 | Nonstandard page `0x01ff`; command meaning unknown. |

Lengths are computed by summing `Report Size × Report Count` for each main item, rounding up, and adding the report ID byte. Output IDs beyond the rows above also exist. Feature IDs `0x05`, `0x06`, and `0x07` are 4, 5, and 5 bytes respectively. Physical labels such as steering, clutch, or brake and the proprietary payload meanings have not been verified. SHA-256 of the descriptor slice: `7e278ea39645190f1c3440efb81cd614ac9f7a0034380ba6d16e0e027f17ba82`.

A read-only Ghidra cross-reference scan recorded no direct references to the three exact USB descriptor starts (`0x67238`, `0x6724a`, `0x6780d`) in the current base project. This does not exclude computed addresses or unresolved code and does not identify a USB dispatch routine.

The archived PS5 comparison base carries the same **1,444-byte** HID descriptor twice (at file `0x61416` and `0x644ea`), under device records with PIDs `0x7092` and `0x7077`, respectively. Each adjacent 225-byte configuration advertises HID and audio and declares that descriptor length. Its ID `0x01` input is **48 bytes**, not the PC/Xbox archive’s **57 bytes**, even under the overlapping PID. The `0x24` and `0x67` report lengths agree, which does not establish matching command semantics. Use the live report layout or a verified descriptor fingerprint to select a decoder; VID/PID alone is insufficient. Neither PS5 descriptor is claimed to be the live active mode (EV-053). Comparing main input items for report `0x01` shows the layouts agree through payload bit 375: seven 16-bit values, one hat byte, a 36-button range, 132 constant bits and an 88-button range. The PC descriptor then adds another 8-bit hat usage and 64 constant bits. This accounts for the entire nine-byte difference without assigning physical control labels (EV-056).

### Passive input capture at rest

A read-only collection (`GENERIC_READ` handle only; no report was ever sent) gathered 24 unsolicited input frames while the wheel sat idle. Every frame carried report ID `0x67` in a 57-byte Windows buffer — matching the descriptor table's 55-byte payload plus ID and one pad byte — and all 24 frames were byte-identical, arriving on a steady 2.851–2.863 s cadence (median ≈2.857 s). No `0x01` joystick traffic flowed at idle, so the joystick report is not periodic at rest; `0x67` is a periodic status heartbeat. The heartbeat payload bytes are recorded locally but their meaning is unknown; do not assign field semantics from idle content alone (EV-062). Update: the Tuner's parser identifies this message as device state; see [report layouts](protocol/tuner-report-layouts.md) (EV-074).

**Correction (EV-074):** the pairings in this paragraph are misaligned. Counting the report ID as byte 0, base 1.92 is bytes 3–4 (`5c 01`), the display marker is byte 18 and pedals 1.04 is bytes 23–24 (`04 01`), each minor first; byte 22 is UI state. The original text follows.

Measured idle content correlates with component versions: payload bytes at offset 1 are `01 5c` (matching base 1.92's major/patch encoding), offset 0x15 carries `01 04` (pedals 1.04), offset 0x11 carries the marker `120` (UI 1.20), and two ambiguous `01 00` (1.00) pairs appear; rim 1.02 and shifter 1.11 do not appear. Reading the heartbeat as a component-version broadcast is a consistent hypothesis, not verified — it needs an after-update capture to confirm the bytes move (EV-066). Separately, the base's RISC-V region carries WCH BLE Device Information Service strings (`Firmware Revision`, `Hardware Revision`, `Manufacturer Name`, `Model Number`), showing the base exposes version data over both USB and BLE paths.

### ARM container personality and telemetry builder

The ARM container is not padding: it carries the wheel's USB identity. Well-formed UTF-16 string descriptors — `Turtle Beach` (0x678f2), `VelocityOne Race` (0x67910), and the Microsoft OS descriptor `MSFT100` with vendor-request byte 0x90 (0x67a40) — appear twice, the second copy at 0x6dc32/0x6dc50/0x6dca0, all inside the ARM slice. Together with the HID descriptors already tied to the adjacent configuration, this marks the ARM firmware as the USB-facing application processor, distinct from the RISC-V region, which contains no such strings (EV-064).

Its decompiled `FUN_08010cbe` builds display telemetry text: `%02d:%02d:%02d` (0x08010fd8) and `%02d:%02d:%03d` (0x08010fec) format minutes/seconds/millis from counter calls, a float renders via `FUN_0802c530`, and results are packed at fixed offsets (8, 0x12, 0x1c, 0x24, 0x2c, 0x30, 0x34) through `FUN_08010c96`. The formats match the shape of defaults stored in the bundled display config (`01:58:329`, `22:42:04`), corroborating the wheel-to-dashboard text path across provenance sets; the byte-offset field order remains inferred (EV-065). Decompile labels are lab names at the verified 0x08010000 slice base, not vendor symbols.

### ARM USB driver architecture

The interrupt-poll and event-handler layer confirms an STM32-class USB device stack (lab names):

- `FUN_08020548` polls up to 8 endpoints, reading endpoint registers at a base + 0xc00 stride-4 table and testing CTR_TX/CTR_RX (0x80/0x8000) — the STM32 USBFS endpoint-register layout.
- `FUN_080203da`/`FUN_08020428` are event handlers over a per-endpoint state byte (states 2–8): reset calls `FUN_08020000`, SETUP dispatches `FUN_0802009e` (SET_ADDRESS via `FUN_0802039e`, SET_CONFIGURATION via `FUN_0801fd6a`, descriptor requests), IN events pull transmit data through `FUN_08020466`.
- `FUN_08020466` is the TX engine: each endpoint structure carries remaining (+0x10), max (+0x14) and a **data-source callback pointer (+0x18)** that the stack calls to fetch packet chunks into the packet-memory area. `FUN_08020b40` encodes the BTABLE count word (BL_SIZE/BL_NUM — the 0x8000 block bit appears for lengths ≥ 0x3f), `FUN_0802075c`/`FUN_08020344` copy PMA↔buffer, `FUN_08020b9e`/`FUN_08020aec`/`FUN_08020ad6` read RX counts and buffer addresses from a stride-8-word endpoint table.

Correction: FUN_08020194 and FUN_080315e8 are twin GET_STATUS/GET_DESCRIPTOR handlers over two separate class instances (device/config/string table pointers at class+0x1c/+0x20/+0x24, class request handler at +0x18) — this explains the duplicated USB descriptor tables as two compiled USB personalities, not a data duplicate (EV-072). No direct function-pointer stores into the TX-callback slot exist in the decompiled output, so callbacks are installed indirectly; heartbeat attribution needs a deeper data-flow pass or an endpoint-attributed capture.

Consequence for captures: the heartbeat (report `0x67`) is produced by an application data-source callback registered at +0x18 of its endpoint structure, not by a linear builder — identifying which callback belongs to which report ID needs either the registration site or a live capture with endpoint attribution (EV-071).

### Pedals and shifter peripheral inventories

Literal-pool constants in the code sections give each component's peripheral usage (verified structural observation; role interpretations are inferred):

| Component | Heavy | Present | Notable absences |
|---|---|---|---|
| Pedals | USB (58 refs), GPIOB (21), RCC (21), SCB (15) | DMA1, TIM1, TIM5, SPI2, USART1, USART3, WWDG, GPIOD | **no ADC1/ADC2 constants** |
| Shifter | TIM5 (11), USB (17), GPIOB (14) | DMA1, TIM1, USART1/3, SPI2, WWDG, RCC | no ADC constants |

Both carry WWDG window-watchdog constants (recovery-relevant) and a USB peripheral — suggesting the pedal/shifter links to the base are USB-peripheral-style rather than plain UART, with USART1/3 also present. Pedals sensing with no on-chip ADC references points to an external converter over SPI2 or PWM/timer-capture sensing via TIM1/TIM5; that reading is a hypothesis for future verification (EV-069).

### Pedals and shifter decompiled

The two ARM component images decompile cleanly: pedals 269 functions and shifter 251, zero failures — the cleanest Ghidra runs of the project — each seeded at its verified reset vector (pedals 0x08010304, shifter 0x080147d0) under stack pointers 0x20006460 and 0x200051d0. Neither image embeds printable strings; the shifter's decompiled code shows byte comparisons against small constants (0x01–0x10) in list-walking patterns consistent with a command-packet parser, recorded as an observation without a protocol claim. Exports stay local under `generated/` (EV-068).

### ARM USB command path

Static analysis of the ARM slice ties the USB link together (lab names; layouts inferred):

- `FUN_08020e66` receives a packet (USB driver region 0x08020ad6–0x08020e66, with transmit candidates FUN_0802009e/0x08020344/0x0802039e/0x08020466 around their own literal pools).
- `FUN_0801badc` dispatches received host commands by first payload byte — observed cases 0x06, 0x23, 0x24, 0x26, 0x30 (with subfields and a 500 ms delay path), 0xa0 (sets state +0x20, snapshots a tick to +0x5c, sets +0x24 = 3, delays 500 ms — consistent with an update-style flow), 0xb0, 0xf0 — updating a device-state record reached through DAT_0801bce0.
- `FUN_0801c57c` is the main loop: polls state flags (+0x13/+0x15/+0x19/+0x1c), compares a tick against a stored timestamp at +0x58 inside a 5000 ms window, range-checks the u16 at +0x2e against [59, 472], and calls the dispatcher.

These payload bytes are command codes inside packets, not the descriptor's report IDs. The state-record field map is inferred from decompiled accesses and remains unverified against live traffic (EV-070).

### Bound icon references

`python -m openvelocity.dgus_bindings SHOW_CATALOG --library N=ICL_CATALOG` checks each icon-range reference against the bundled catalog indexes: 1,047 complete, 46 sparse, one empty slot (page 1, library 16, slot 1999). A sparse range is not assumed to be a runtime error. See EV-057.

### Native limits

Counts are the result of this static analysis configuration, not a proven function census. Generic RISC-V can decode data as code; some returned pseudocode has unresolved-instruction or overlapping-symbol warnings. Four base entries (`0x5f52a`, `0x5f5a8`, `0x5f8f0`, `0x5f9f8`) failed; the first-pass assembly listings are not yet verified as real code. There is no reliable full call graph, complete hardware map, or proof of what runs the motor-control loop. Any separate motor controller's code is not identified in this archive.

## RMD UI 1.20

DWIN's [T5L DGUS II guide](https://ecdn6.globalso.com/upload/p/1355/source/2024-07/T5L_DGUSII-Application-Development-Guide-V2.9-0701.pdf), chapters 3.3.2.4 and 7, documents the role of file 22 (variable initialization) and file 14 (32-byte display-control instructions). These are resources interpreted by the display; neither is a dump of the panel's executable firmware. The guide corroborates the `0x5a`, type, SP, description length, and VP fields. It does not establish the vendor's exact panel model or every field in its compact directory.

### Bundled display assets recovered from the Tuner

The archived `VelocityOneTuner.dll` embeds four display resources in the managed `VelocityOneTuner.g.resources` set: `assets/images/14showfile.bin`, `22_config.bin`, `16_bg.icl`, and `23_icon.icl` (all under `assets/images/`). The extracted show/config pair differs byte-for-byte from the archived CDN pair associated with the 1.20 marker. The embedded show file parses as 59 groups and 1,217 controls; its version is unverified. Treat the embedded assets as a separate provenance set, not as a matching 1.20 package.

```sh
python -m openvelocity.tuner_assets /path/to/VelocityOneTuner.dll generated/firmware-ui/tuner-embedded
```

The two `DGUS_3` ICL libraries have a big-endian offset table starting at byte `0x10`. For these samples the big-endian word at `0x0d` plus one gives the slot count (2,193 for library 16 and 2,009 for library 23). All 429 and 1,335 nonzero unique offsets point to records with a JPEG-like marker at record offset `+10`. Pillow initially decoded only 309 unmodified slices. The rest carry one to three zero-padding bytes inside the JPEG Start of Scan header. Normalizing the header length and removing only those padding bytes (without altering scan data) enabled full pixel decoding of all 1,764 bundled records, including 59 backgrounds at 854×480. `python -m openvelocity.dgus_icl LIBRARY --extract-jpeg NEW_IGNORED_DIR` exports local viewing copies. The original libraries are unchanged; whether these assets match CDN UI 1.20 remains unverified (EV-055). The `dgus_icl` catalog now bounds each record by the next occupied slot and exports its index, dimensions, and raw undecoded fields. All 1,764 record dimensions agree with their JPEG frame headers. In the bundled show file, the two slider controls and rotating icon resolve to populated library-23 slots 294, 1011, and 61 respectively (EV-054). Run `python -m openvelocity.dgus_icl /path/to/23_icon.icl` to reproduce the structural catalog. No panel executable was identified. Architectural conclusion (2026-12-30): none is expected in the distribution — the RMD panel executes DWIN's factory DGUS kernel, and the update path ships only data files (`14ShowFile.bin`/`22_Config.bin`/ICLs, EV-020); the panel link itself is driven by the ARM container's USART1/UART4 (EV-099). "Panel executable unknown" therefore reduces to "factory kernel, not shipped", pending any counter-evidence.

### Page inventory

`python -m openvelocity.dgus_pages SHOW_CATALOG` joins each page's controls with their text defaults. Across the bundled 59 pages it classifies 1,091 variable icons, 80 text controls, 42 numeric fields (VPs 4374–5265), two sliders (pages 14 and 44), one icon rotation (page 17) and one animation (page 0); 83 background references cover 26 pages. Joined initialization text includes lap-like, delta-like and clock-like defaults (`01:53:455`, `-00.12`, `22:42:04`), odometer-like `11462`, brake-balance-like `+1.0`, `100%`, `Ass`, a `V1.0.0` version string at VP 4877, and `13.16`/`13.18` at VPs 4981/4985. These are stored defaults, not verified field labels; their reading as lap/delta/clock/pressure values is inferred only (EV-063).

Corrected length model (EV-059): every record region length equals the record header fields at `+4` plus `+6` exactly (1,764/1,764); the earlier one-to-two-byte "mismatch" was a probe artifact from reading those fields at shifted offsets, and `dgus_icl` now rejects any disagreement. The 8–11 zero bytes after the last `ffd9` in each region are required for decoding (EV-060): cutting a slice there raises "broken data stream", so they act as entropy-stream tail rather than padding, and no End-of-Image marker sits at the region end. Decoding still requires the Start-of-Scan normalization: without it only 26/429 backgrounds and 283/1,335 icons decode, and those are the records whose scan header needs no fix. A decoded sample background was visually verified as complete, coherent dashboard artwork (lap-time, delta, speed, gear, tire, fuel and brake-balance panels); black or flat frames are genuine assets. What the header field at `+4` means and why the streams end without an End-of-Image marker remain unverified. The four binaries, their hash manifest and catalog are local-only under `generated/firmware-ui/tuner-embedded/`. See EV-051.

### Authored display packages

The encoders in `src/openvelocity/dashboard.py` can now author the three display files from scratch: `icon_record`, `text_record` and `numeric_record` mirror the archived 32-byte control layouts (including the observed non-zero text and numeric tail bytes), `encode_show` reproduces the directory with its erased terminal record, `encode_init` writes BE defaults into the user window, and `encode_icl` emits a bounded one-slot `DGUS_3` library. Unknown header and tail bytes are copied from caller-supplied templates rather than guessed, and `encode_init` rejects defaults that leave the user window or overlap another write — word-addressing means an 8-byte text default spans four VPs, which the first demo build caught as a real collision.

`tools/dashboard/build_demo.py` renders a 854×480 background, builds a one-page package (background icon, text VP 0x1400 `OV READY`, numeric VP 0x1410) under `generated/firmware-ui/custom-dashboard/`, validates it with the repository parsers and renders a human preview. Scope: byte-for-byte format compatibility with the archived layouts as parsed here; acceptance by the panel's own firmware is unverified, and this tool performs no device write (EV-067).

### Tuner-to-display boundary

The archived Tuner’s async `UpdateRMD` callback calls `WriteRMD` and has a separate `WriteUIComplete` call. Its `WriteRMD` state machine has call sites for `WriteUIPiece`, `WriteUIFlush`, a delay, and `WriteUIBlock`. Piece, flush, completion, and the async block path reach `RaceDevice::WriteSync`, which calls `HidApiWarpper.HidDevice::Write`. This establishes a host-side HID path for the update resources, not the wheelbase-to-panel protocol, runtime timing, or a panel executable. No update was initiated. See EV-050.

### Offline resource catalog

Run the original project parser against local archive files:

```sh
python -m openvelocity.dgus_catalog /path/to/14ShowFile.bin /path/to/22_Config.bin
```

| Resource map | PC/Xbox | PS5 comparison |
|---|---:|---:|
| Contiguous directory groups (candidate pages) | 59 | 58 |
| 32-byte controls with `0x5a` marker | 1,250 | 1,099 |
| Variable icons (`0x00`) | 1,123 | 981 |
| Numeric data (`0x10`) | 43 | 41 |
| Text (`0x11`) | 80 | 74 |
| Other type IDs (`0x02`, `0x04`, `0x05`) | 4 | 3 |
| Nonzero initialized user-variable words | 520 | 457 |

The BE header word at `0x08` is the index of the last populated directory entry in both archives, not the number of populated groups. Four-byte entries at `0x10` give a record count and a BE byte start offset. The final groups start at PC `0xda80` (14 records) and PS5 `0xc7c0` (13 records), each followed by an empty directory entry pointing to a single 32-byte all-`ff` terminator at EOF. The parser checks the extra entry against that structure rather than assuming every DGUS file uses an inclusive index. The entire span between the final populated entry and `0x4000` consists of empty directory entries pointing at the same terminator: 4,033 on PC and 4,034 on PS5. The parser reports this only when the whole span matches. See EV-042/046. File 22 words are cataloged only across the documented user-variable window; the observed four-byte trailer is left uninterpreted. `generated/firmware-ui/` contains both full catalogs with per-control offsets and pointers. With `--details`, the catalog records selected documented fields for all six observed control types, covering **all 1,250 PC/Xbox controls and all 1,099 PS5 comparison controls**. PC examples include a two-picture animation at file `0x4020` with a 1-second interval, two vertical sliders at `0x6d00` and `0xb3a0`, and a rotating icon using VP `0x1252` at `0x7580`. The parser preserves raw endpoints and unknown fields rather than assigning them semantic labels. See EV-040. Icon controls in the earlier catalog referenced libraries 23 and 16; the final groups add 13 PC and 12 PS5 icon records. All text controls in both versions reference font IDs `(0, 0)`. The detailed catalog now also joins every text control to the corresponding initialization-file bytes at `2 × VP`, bounded by the user-variable window. The 80 PC/Xbox and 74 PS5 text controls reference the same 18 distinct `(VP, length)` defaults with byte-identical contents; 15 have printable ASCII prefixes. These are stock initialization values, not field labels, current telemetry, or installed software versions. Non-ASCII data and bytes after the first NUL are retained as hex in the local catalog (EV-044). The catalog also checks non-sentinel SP pointers: the 54 PC controls reference 11 description ranges and the 10 PS5 controls reference seven, all backed by zero bytes in file 22. The archive therefore does not preload nonzero values in those ranges; it does not show whether pages or another component populate them at runtime (EV-048). These are resource IDs, not recovered bitmap or font contents. The layouts are not pixel-perfect reconstructions: asset data, page names, panel resolution, and live variable semantics remain unverified.
