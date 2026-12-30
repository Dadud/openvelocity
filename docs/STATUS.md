# STATUS

**Session:** 2026-12-29 (Phase 0 — evidence baseline and reproducibility)
**Operator:** user-directed; work performed by Hermes agent (per OpenVelocity launch prompt).

## Completed this session

### A. Bootstrap
- `D:/Projects/openvelocity/` git repo created (the archive repo is untouched and read-only).
- Layout: `src/openvelocity/` package, `tools/{inventory,image-inspector,capture-decoder}/`,
  `tests/`, `docs/`, `generated/` (ignored). `pyproject.toml` (stdlib-only core; optional
  `dnfile`/`pytest` extras). MIT LICENSE with explicit vendor-material scope note.
- Config mechanism: `--archive` flag > `OPENVELOCITY_ARCHIVE` > `config.local.toml`
  (gitignored) > default. `config.example.toml` tracked.
- Docs scaffolded: STATUS, hardware-matrix, firmware-map, evidence.tsv, safety, recovery,
  HANDOFF-notes, protocol/capture-plan, decisions/0001. Roadmap committed at
  `docs/VelocityOne_Race_Roadmap.md`.
- Archive verified through the new tool: **37/37 payload hashes verified, 0 mismatch,
  0 missing, 0 parse errors** (`openvelocity manifest verify`).

### B. Binary analysis
- `image_inspector.py`: entropy, ASCII/UTF-16 strings with offsets, ARM Cortex-M vector-table
  candidate detector, RISC-V J-type JAL decoder + trampoline probe, DGUS signature/structure
  probe, byte-compare. Run over 8 archived images → `generated/inspection.json`.
  Key results in `docs/firmware-map.md` and `docs/evidence.tsv`.
- `netmeta.py` (dnfile): P/Invoke tables, type/method name inventory, update-method →
  ldstr-literal xref (linear IL scan; limitation documented). Run on HidApiWarpper.dll,
  TB.Core.dll, VelocityOneTuner.dll → `generated/netmeta_*.json`.
- **Tuner xref complete** (177 update-named methods scanned, 15 with hits, 1.5 s after
  metadata load): component routing now method-level evidence — `Update` → wheel rim bin;
  `UpdateFirmware` → base + shifter + ps5 base; `UpdateRMD` → 14ShowFile + 22_Config;
  `LoadUIVersion`/`LoadFirmwareMD5` → version/MD5 sidecars; `SelectFirmware` → local
  `*.bin` file dialog exists (local-file flash path). Pedals payload referenced by NO
  scanned method (EV-025, open).
- **Transport facts**: HidApiWarpper imports all 18 hidapi functions including
  `hid_send_feature_report` / `hid_get_feature_report` → feature reports are in the
  vendor channel (EV-023); transport abstraction must cover input/output + feature.
- DGUS: `14ShowFile.bin` signature `\x14"DGUS_2"` confirmed; naive length-prefixed record
  walk REJECTED by the data; post-signature bytes show 4-byte-periodic records carrying
  VP-like values in 0x4000–0x7FFF — grammar unconfirmed (EV-014, EV-021, EV-022).

### C. Protocol/client groundwork
- `devices.py`: live Windows PnP enumeration (PowerShell, read-only) with serial masking;
  wheel present (VID 10F5 PID 7077; MI_00 HID game controller, MI_01 audio).
- **Live HID caps read (increment, same session)**: `tools/hid-inspector/read_caps.py`
  queries HIDP caps via access-0 handle — no reports sent. Results (EV-027): top-level
  collection = GenericDesktop/Joystick (0x04); **input 57 B, output 64 B, feature 5 B**;
  142 input data indices; 49 output value caps / 74 output indices (vendor command
  surface); 22 feature indices (vendor query surface); 31 link collections. This gives
  the Phase-1 typed parser concrete report sizes.
- `capture.py`: strict JSONL capture container parser (bounds-checked, fuzz-tested,
  decode-only) + `capture decode` CLI; synthetic fixtures only, no real captures yet.
- CLI implemented and exercised live: `devices`, `info`, `doctor`, `manifest verify|json`,
  `inspect`, `compare`, `capture decode`, `netmeta`.
- Passive capture plan documented: `docs/protocol/capture-plan.md` (owner-operated).

## Test results

`python -m pytest` → **29 passed, 0 failed** (synthetic fixtures only).
Fixtures found a real bug pre-emptively: the manifest parser regex initially could not
handle right-aligned size fields — it would have failed against the real archive.

## Verdicts that changed vs. the handoff

- Pedals PC == PS5 payload: now **hash-verified byte-identical** (was asserted by size only).
- Base PC vs PS5: first differing byte at offset 108; 341,514 differing bytes; 24.29% similar
  (same 451,096 size). See EV-012.
- RIM/F1 images: long low-density prefix confirmed (head-4KB entropy ≈ 0.37) consistent with
  a NOP sled / sparse table region after the JAL trampoline.
- Component→payload routing promoted **inferred → observed** for base/rim/shifter/pedals/RMD
  via the Tuner method ldstr xref (EV-020 + EV-026 resolution).
- RMD display UI flashing is confirmed to be the `UpdateRMD` flow over exactly
  `14ShowFile.bin` + `22_Config.bin` — no other UI files exist in that flow.
- A local-file flash path exists (`SelectFirmware` `*.bin` dialog) — relevant for future
  validated-package work, NOT to be used on hardware in this phase.
- Tool lesson recorded: xref hit keys must be token/rid-based — name-keyed dicts silently
  collide same-named methods (EV-025 → EV-026).

## Blockers / open

- **No-reboot hardware evidence:** `python tools/hid-inspector/read_report_map.py`
  read cached Windows HID capabilities with a query-only handle. IDs `0x24` and `0x67`
  appear in both input and output on usage page `0x01ff`; PID force-feedback usage
  `0x000f` appears in input, output and feature caps. These are descriptor facts, not
  observed transfers; no vendor semantics assigned. This supersedes the earlier
  assumption that aggregate output/feature caps describe vendor traffic.
- `python tools/hid-inspector/read_input.py` opened the joystick read-only, but no
  unsolicited input arrived within the idle read window. No raw capture was created.
- USBPcap still needs a reboot to activate here. Native Windows USB ETW is a separate
  no-reboot route: local `logman` found the xHCI `FullDataBusTrace` keyword (0x100),
  but starting an ETW session from the current shell failed with access denied.
  No stock Tuner traffic was captured.
- The .NET xref now resolves declaring types and keys each result by MethodDef token.
  A clean rerun on the archived Tuner found **30 matching methods out of 177 scanned**
  (previously reported 15 after same-name results overwrote one another). The regression
  fixture reproduced the collision before the fix; **30 tests passed** after it.
  The scan still finds literal references, not runtime call order or hardware routing.
- Device-side authentication, bootloader entry, and installed firmware versions: unknown.

## Phase 1 checkpoint — offline input replay

- `python -m openvelocity capture replay fixtures/synthetic-race-input.jsonl` replays
  input frames in file order and prints metadata only. It refuses malformed traces,
  empty or unknown input IDs, and output/feature records; it never opens a device.
- The Windows Race profile classifies IDs by cached usage pages (EV-031). The fixture
  is synthetic; no per-report wire lengths, field offsets, or vendor semantics are
  asserted. Replay does not reproduce timing or Tuner transactions.
- Continued in the existing Python toolchain to exercise the capture format without
  hardware or additional dependencies. Rust is not configured on this host. Verified:
  38 tests passed, the replay CLI accepted all four synthetic input records, and 37/37
  archive entries matched. Gate 1 remains open until there's a real passive trace and
  known report layouts.

## Phase 1 checkpoint — instruction-aware Tuner xrefs

- Replaced the byte-pattern scan with bounded CIL instruction decoding using optional
  `dnfile==0.18.0` and `dncil==1.0.2`. The regression fixture contains a fake `ldstr`
  inside an `ldc.i8` operand; the old scanner accepted it, and the decoder rejects it.
- The archived Tuner produced the same 30 hit sets in 177 scanned methods, with no
  instruction decoding failures. See EV-032. Static references still do not establish
  call order or live Tuner behavior.
- Verified: 38 tests passed; 37/37 archive files matched.

## Phase 1 checkpoint — version and status call sites

- `netmeta --calls METHOD_REGEX` exports static call sites with MethodDef/MemberRef
  labels, metadata tokens and IL offsets. Unresolved tokens are preserved rather than
  guessed. Local output: `generated/netmeta_race_read_calls.json` (ignored).
- Six selected Tuner methods decoded with no failures (EV-033). `LoadVersion` and
  `LoadUIVersion` reference the HTTP helper; `SetInstalledVersion` references release
  number and UI state getters. `ReadState` references `WriteAsync`, so the method name
  does not imply a receive-only query. No device request was constructed or sent.
- This is a static call-site list, not a runtime trace or an ordering guarantee.

## Native firmware checkpoint — wheelbase, rim, and RMD

- [Wheel/UI analysis](wheel-ui-analysis.md): Ghidra produced pseudocode for 952/956
  discovered base functions and 129/129 discovered rim functions after following the
  startup handoffs. Native coverage and semantics remain incomplete.
- The base image contains a 1,475-byte HID descriptor corroborated by the live Windows
  profile, yielding report-specific lengths. No vendor packet semantics are inferred.
- The RMD catalog decodes 58 candidate page groups / 1,236 control headers and enumerates
  520 nonzero initialized variable words on PC/Xbox. The UI resources are not panel code.
- Raw outputs stay ignored; no binaries or captures were committed. No hardware actions.

## Native checkpoint — QingKe instructions and display controls

- EV-037: decoded all eight Xwchc memory opcodes for known instruction boundaries.
  This corrects the generic rim decompiler at `0x5888`; call sites in `0x3f5e` read
  two timer counters and accumulate wrap-corrected deltas. Physical pin assignments
  and the rest of the native code remain open.
- EV-038: DGUS `--details` interprets known fields in 1,232 PC controls and 1,083 PS5
  controls. Exact libraries are referenced by ID; asset contents and live meaning
  are not recovered. Local output: `generated/firmware-ui/*-details.json`.
- Verified: 57 tests passed, both real catalogs built, and all 37 archive entries matched.

## Native checkpoint — corrected rim decompilation and six DGUS control types

- EV-039: a separate QingKe Ghidra language passed eight synthetic mnemonic and memory-width checks. The corrected rim pass emitted 180/180 function bodies. The timer routine produces two byte-sized snapshot differences every 11 calls; the consumers and physical channel labels are unresolved. The base remains on the generic baseline.
- EV-040: all 1,236 PC/Xbox and 1,086 comparison controls now have decoded fields for their respective types. Catalogs: `generated/firmware-ui/*-details-r2.json`. Panel executable, stock assets, and runtime VP meanings remain unverified.
- Verified: 60 Python tests, both real catalogs, all 37 archive entries. No hardware actions.

## Native checkpoint — directory correction and rim call site

- EV-041: the rim counter routine has a direct call at file `0xb462`, conditional on four bytes being zero. Its parent function and the sample consumers remain unresolved.
- EV-042: both DGUS archives have one extra populated directory entry beyond the former loop limit. Corrected totals: 59 groups / 1,250 PC controls, 58 / 1,099 PS5 comparison controls. Both regenerated catalogs end in one 32-byte terminator; the panel executable remains unavailable.
- Verified: 62 tests, 37 archive entries, and both `generated/firmware-ui/*-details-r3.json` catalogs.

## Native checkpoint — rim input bits and RMD text defaults

- EV-043: located the rim input sampling path at `0xb04a`; its GPIO input helper and RAM writes connect actual sampled bits to the timer gate. Physical labels and the packet consumer are still unknown.
- EV-044: linked all archived text controls to their 18 distinct initialization byte ranges; both variants have identical values for those ranges. Detailed catalogs: `generated/firmware-ui/*-details-r4.json`. These values do not recover the panel program.
- Verified: 64 tests, 37 archive entries, both catalogs. No hardware activity.

## Native checkpoint — rim link address and DGUS directory fill

- EV-045: reconciled the rim’s absolute launch references and decoded a 12-entry selector jump table using link base `0x8000`. Rebased QingKe decompilation emitted 234 bodies. The selector byte is part of the timer gate, but its physical labels and the downstream delta consumer remain unknown.
- EV-046: classified the full pre-control directory through file `0x4000`; all unused entries point to the single erased terminator. Both real `generated/firmware-ui/*-details-r5.json` catalogs verified.
- Verified: 65 tests, 37 archive entries, both catalogs, and the read-only Ghidra pass.

## Native checkpoint — recovered sampler and display description ranges

- EV-047: recovered the rim sampler by supplying its switch edges. Corrected EV-041: nonzero input on the inspected path clears state before rejoining the timer call; it does not skip the call. Isolated averaging loops and related ADC/DMA setup without claiming the sample layout is settled.
- EV-048: checked description ranges for every non-sentinel DGUS SP. The detailed `*-details-r6.json` catalogs show zero-filled file-22 backing for all ranges. Runtime writes to those ranges remain unobserved.
- Verified: 66 Python tests, both real catalogs, all 37 archive entries, and the read-only Ghidra sampler export.

## Native checkpoint — ADC bounds and Tuner RMD transport

- EV-049: transfer flags and the sampler’s immediate were independently decoded. Only the first six of the sampler’s 30 strided pairs fit the observed 60-halfword DMA window. Do not label the averages as a direct ADC channel demultiplex until another writer or runtime configuration is identified.
- EV-050: inspected the archived Tuner’s async RMD methods and confirmed that piece, flush, block, and completion operations reach the HID wrapper. Static call inventory: `generated/firmware-ui/tuner-rmd-routing.json` and `tuner-rmd-writesync.json`. The downstream panel transport is not established.
- Verified: 66 tests, all 37 archive entries, and 16 selected RMD managed methods plus the separate wrapper boundary method decoded without failures.

## Native checkpoint — embedded RMD assets and rim comparison

- EV-051: extracted four named RMD resources from the managed Tuner archive. The embedded show/config differ from the CDN pair. The embedded libraries provide background and icon payloads; their partial JPEG compatibility is not complete image decoding.
- EV-052: the PS5 rim contains byte-identical copies of the sampler’s two averaging loops and the DMA helper flag setup at shifted offsets. The F1 image matches the setup block but not that sampler sequence. Scope remains offline and comparison-only.
- Verified: 67 tests, 37 original archive entries, four extracted asset hashes, and the embedded catalog. Vendor resources remain local.

## Native checkpoint — indexed ICL artwork and base descriptor comparison

- EV-053: independently parsed the PS5 comparison base’s two identical 1,444-byte HID descriptor copies. One reuses the PC/Xbox PID, but its report `0x01` input length is 48 bytes rather than 57. PID alone cannot select the PC input decoder.
- EV-054: indexed all 1,764 embedded artwork records, checked their dimensions against embedded JPEG headers, and resolved three concrete bundled widget-to-asset references. Pixel decoding is still partial; no stock binaries were committed.
- Verified: 72 tests, 37 archive entries, both ICL catalogs, and three HID descriptor parses.

## Native checkpoint — bundled artwork decode and exact HID layout delta

- EV-055: isolated zero padding in the JPEG scan header and implemented a bounded normalization for local viewing copies. Pillow fully decoded 429/429 backgrounds and 1,335/1,335 icons. Originals and exports stay local.
- EV-056: exact descriptor-level difference in joystick report `0x01` is a second hat byte and 64 constant bits at the end of the PC payload. No claim about physical control labels or a live PS5 mode.
- Verified: 73 local tests, 37 archive entries, both bitmap sets, and descriptor bit accounting.

## Display checkpoint — icon binding audit and ARM slice

- EV-057: checked every icon-range reference in the bundled 1.20 show against the embedded library indexes.
- EV-058: proved the base image also contains an ARM firmware container at file 0x48000 (vector SP 0x2000f720, reset 0x08022c68, Thumb code at 0x08022c68) and produced pseudocode for 648 discovered functions in that slice. No hardware actions.
- Verified: 74 tests, 37 archive entries, the icon binding report, and the read-only ARM Ghidra export.

## Display checkpoint — corrected bitmap length model

- EV-059: record region length equals the header fields at +4 and +6 exactly across all 1,764 records; the earlier mismatch was a probe artifact, now guarded by dgus_icl.
- EV-060: the zero bytes after each region's last JPEG marker are entropy-stream tail required for decoding; Start-of-Scan normalization remains required for most records; representative artwork visually verified as complete dashboard art.
- EV-061: retrying the four remaining RISC-V base functions produced no new bodies (two bad-p-code upstream faults, two decompiler crashes); assembly listings stay the fallback.
- Verified: 77 tests, 37 archive entries, regenerated catalogs under the stricter invariant.

## Protocol checkpoint — passive rest capture

- EV-062: 24-frame read-only idle capture shows report 0x67 as a byte-identical ~2.857 s heartbeat and no 0x01 traffic at rest; descriptor lengths corroborated against live frames. Collection used GENERIC_READ only; no reports were sent.
- Verified: 77 tests, 37 archive entries; the capture file and tool timeout option are local.

## ## Display checkpoint — page inventory

- EV-063: new dgus_pages module joins per-page controls with text defaults across the bundled 59-page set; classified every widget type and recovered stored default strings including a V1.0.0 version text. Interpretations remain inferred.
- Verified: 80 tests, 37 archive entries, and the page inventory under generated/firmware-ui/tuner-embedded/pages.json.

## ## Wheel checkpoint — ARM container personality

- EV-064: USB string descriptors (Turtle Beach, VelocityOne Race, MSFT100 WCID with vendor request 0x90) found twice inside the ARM slice; ARM firmware identified as the USB-facing application processor.
- EV-065: decompiled ARM function builds dashboard text with mm:ss(+ms) and clock formats matching bundled config defaults; cross-provenance corroboration of the wheel-to-display text path.
- Verified: 80 tests, 37 archive entries; no vendor binaries committed.

## ## Wheel checkpoint — heartbeat version correlation

- EV-066: idle heartbeat byte pairs match base 1.92 (offset 1), pedals 1.04 (offset 0x15) and UI marker 120 (offset 0x11); rim 1.02/shifter 1.11 absent. Version-broadcast reading recorded as hypothesis; base also carries WCH BLE DIS revision strings on the RISC-V side.
- Verified: 80 tests, 37 archive entries; capture stays local.

## ## Display checkpoint — authored dashboard package

- EV-067: dashboard.py encoders author show/init/ICL packages from scratch; first demo build caught a real VP-overlap collision (text spans four VPs) now guarded. Demo package validated by all repository parsers plus visual preview; panel acceptance unverified, no device write.
- Verified: 86 tests, 37 archive entries; artifacts local under generated/firmware-ui/custom-dashboard/.

## ## Wheel checkpoint — pedals and shifter decompiled

- EV-068: pedals (269 functions) and shifter (251 functions) fully decompiled with zero failures at verified reset vectors; no embedded strings; shifter shows packet-parser-like byte comparisons (observation only).
- Verified: 86 tests, 37 archive entries; exports local.

## ## Wheel checkpoint — component peripheral inventories

- EV-069: literal-pool scan identifies each component's peripheral set (pedals USB-heavy with WWDG and no on-chip ADC; shifter TIM5-heavy). Sensing-over-SPI/capture hypothesis recorded for future verification.
- Verified: 86 tests, 37 archive entries.

## ## Next highest-priority tasks (P1)## Next highest-priority tasks (P1)## Next highest-priority tasks (P1)## Next highest-priority tasks (P1)## Next highest-priority tasks (P1)## Next highest-priority tasks (P1)## Next highest-priority tasks (P1)## Next highest-priority tasks (P1)

1. Collect an owner-approved passive Tuner trace and use it to validate report IDs,
   lengths, and field layout before adding typed decoders.
2. Keep static version/status findings separate from any captured transactions.
3. Map DGUS control-specific fields and validate descriptor-declared joystick usages against read-only input captures.
4. Rust `velocity-core` scaffolding decision record when transport work starts (Phase 1).
