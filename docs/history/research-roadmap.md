# OpenVelocity — VelocityOne Race firmware overhaul

> **History, except the gates in section 4, which still apply.** Our own firmware is a main goal, not a stretch one (decisions 0005 and
> 0006), and section 7 is replaced by the [backlog](../backlog.md).
**Development roadmap • 2026-12-29 • Working project name**

> This is the research roadmap: its phases and gates decide what is **safe** to do. What ships
> in which release is decided by [ROADMAP.md](../../ROADMAP.md) ([decision 0002](../decisions/0002-staged-releases.md)).
> Sections 2 and 3 describe the owner's original private archive and launch layout; paths
> there are the owner's machine, not requirements. Configure your own archive with
> `--archive`, `OPENVELOCITY_ARCHIVE` or `config.local.toml`.

## 1. Mission

Build an independent, open-source software and firmware ecosystem for the Turtle Beach VelocityOne Race. Preserve the original hardware and recovery options, improve configuration and telemetry, and progressively replace proprietary components only when their interfaces and safety behavior are understood.

The primary target is the original PC/Xbox VelocityOne Race, not the KD3 or PS5 variants. Initial deliverables must run with the original firmware installed. Aim for Windows and Linux (including SteamOS/Bazzite) support. Treat Xbox/PS5 interoperability as separate work; never promise console compatibility or bypass console authentication.

**Success:** an independent tuner, documented protocols, custom RMD dashboards if feasible, tested recovery tooling, and a technically justified path toward replacement firmware for each component. A full wheelbase firmware replacement is a stretch objective, not a prerequisite to shipping useful tools.

## 2. Starting evidence and boundaries

The supplied HANDOFF.md describes an archive on the user's Windows PC:

`D:/Projects/velocityone-firmware/`

Read HANDOFF.md, README.md, MANIFEST.txt, manifest_table.md and the supplied firmware/application binaries before making assumptions. The roadmap is based on that handoff, not a new examination of those binaries.

| Subsystem | Handoff-reported evidence | What remains unknown |
|---|---|---|
| Base | System image 1.92, 451,096 B; WCH CH58x-family BLE string; USB 10f5:7077 | Exact SoC, flash layout, architecture, motor-control processor, authentication, boot recovery |
| Rim | Wheel image 1.02, 51,172 B; CH32V20x-family string | Exact part, board revision, radio/wired interface |
| Pedals | 1.04, 64,100 B; ARM vector table | MCU, link protocol, load-cell ADC/calibration, bootloader |
| Shifter | 1.11, 39,428 B; ARM vector table | Which physical component the image actually targets; not necessarily Multi-Shift |
| RMD | UI 1.20; DGUS_2 signature and 14ShowFile.bin / 22_Config.bin | Exact display, VP/SP map, resource packing, transfer behavior |
| Optional F1 rim | 1.00, 60,488 B; CH32V20x-family string | Exact hardware and compatibility |
| Tuner | WPF/.NET 8 app with HID wrapper and update routines | Report IDs, transactions, component routing, timeouts |
| PS5/KD3 | Separate images archived | Not safe to cross-flash; keep segregated |

### Evidence rules

- An embedded library string suggests a platform; it does not prove the exact chip or instruction extensions.
- Decode RISC-V instruction words and ARM vector tables independently, including endianness, reset address, load base, and actual executable ranges. A plausible image size does not prove a full-flash dump.
- Host-side MD5 establishes a checksum workflow, not device-side acceptance, authenticity or permission to flash arbitrary code. MD5 is not a modern security signature.
- Archive payloads are not equivalent to chip readbacks. Do not assume bootloader, calibration, licensing or identity data are present.
- The base is a high-torque powered device. Prove the relationship between its USB/BLE processor and motor-control electronics before proposing any firmware migration.
- The DWIN file type is promising, not proof that an arbitrary dashboard is supported. Confirm the actual panel, resource map, versioning and recovery.
- Treat the archive as private. Never commit vendor binaries, keys, device serials, private captures or unredacted proprietary material to a public repository. Publish original code, independently written interoperability specifications and sanitized evidence instead. Respect applicable licenses and authentication boundaries.

Maintain `docs/evidence.tsv` with: ID, artifact/hash, component, offset or capture frame, observation, interpretation, confidence, reproducible command, date, reviewer. Every protocol claim must reference an evidence ID. Confidence: verified / observed once / inferred / unknown.

## 3. Architecture and repository

Use a new git-tracked directory (for example `D:/Projects/openvelocity`), leaving the firmware archive untouched. If the user has already created a repo, inspect it before starting another. Keep captures and firmware as ignored, local paths; store SHA-256 manifests separately.

```text
openvelocity/
  README.md
  AGENTS.md
  LICENSE                 # suggested MIT for original code, confirm dependencies
  docs/
    HANDOFF-notes.md
    evidence.tsv
    hardware-matrix.md
    protocol/
    firmware-map.md
    safety.md
    recovery.md
    decisions/
    STATUS.md
  tools/
    inventory/
    image-inspector/
    capture-decoder/
    rmd/
  crates/
    velocity-core/        # device IDs/types, framing, serialization
    velocity-transport/   # HID transport interface + replay/mock
    velocity-protocol/    # proven commands and component adapters
    velocity-cli/         # inventory, status, capture replay
  apps/
    tuner/                # later, UI on top of stable core
  firmware/
    rim/                  # later, as targets are verified
    pedals/
    shifter/
    base/
  fixtures/               # synthetic, sanitized, or user-approved only
  tests/
  .gitignore
```

Suggested: Python 3 for offline analysis (standard library first); Rust for long-lived typed protocol and HID client; a lightweight cross-platform GUI after protocol stabilization. These are design recommendations, not hard dependencies. Do not adopt heavyweight GUI infrastructure before CLI milestones. Use available, maintained tools and pin reproducible dependencies. Record architectural changes as short decision records.

Separate the transport interface, protocol parser, component semantics and UI. Support a strict replay/mock transport alongside hardware transport. Keep all actions read-only by default, with a whitelist of known report patterns. Treat unknown or malformed device data as errors; log sanitized diagnostics.

## 4. Roadmap with completion gates

### Phase 0 — Evidence baseline and reproducibility

**Work**
- Verify archive inventory and hashes, note missing artifacts, and identify file types. Preserve original timestamps where useful; never alter source files.
- Build a machine-readable manifest containing versions, sizes, hashes, variant applicability, and known sidecar availability.
- Inspect locally supplied managed assemblies with an appropriate .NET metadata/decompiler tool; extract the update call graph without publishing decompiled source.
- Build offline image-inspection tools for entropy, strings, vector-table candidates, code regions, magic headers and comparison of supplied images.
- Identify available local tooling: .NET inspection, RISC-V and ARM disassemblers, HID capture viewers, DWIN development tools. Confirm exact installed versions and capabilities.
- Document device enumeration and reported firmware versions without changing settings or entering update mode.

**Gate 0:** reproducible inventory tests, source archive hash checks pass, evidence register exists, components clearly separated, uncertain observations documented.

### Phase 1 — Passive protocol research and offline simulator

**Work**
- Trace managed method calls and wrapper entry points; document buffer sizes, report IDs, transport calls, return/error handling, and component selection where supported by evidence.
- Analyze existing captures first. If no captures exist, prepare a plan for user-operated USB capture during normal Tuner read/configuration activity. No automated firmware writes.
- Distinguish enumeration, input reports, queries, configuration transactions, telemetry/display traffic, and update traffic.
- Compare Windows USB observations with the upstream Linux HID PID/FFB driver and standard HID report descriptors. Identify gaps between standard HID PID and proprietary configuration.
- Define typed packet representations, validation, test vectors, mock replies and replay traces. Add timeouts, bounded retry behavior and graceful disconnect handling.

**Gate 1:** passive/read-only behaviors reproduce from evidence; no speculative output reports; complete parser unit tests including truncation, invalid lengths and unexpected IDs; sanitized captures documented.

### Phase 2 — Independent OpenVelocity Tuner

**First release (v0.1)**
- CLI: `openvelocity devices`, `info`, `manifest verify`, `capture decode` and `doctor`. Commands must not issue undocumented output reports.
- Display detected USB properties, available read-only firmware status, component identification and diagnostic logs; unknown fields explicitly marked.
- Support replay mode and synthetic fixtures, plus clear Windows/Linux permission and driver guidance.
- Add a read-only live input monitor for steering, pedals and buttons. Raw and scaled values should be distinguished.

**Second release (v0.2; controlled hardware testing)**
- Add proven non-motor configuration paths, with current value retrieval, preview, backup and restoration.
- Expose round-trip profile management: export/import, game presets, per-device config, diff, validation, and manual apply. Include compatibility schema and range enforcement.
- Build an accessible GUI on the stable protocol layer with wheel, pedals, rim, profiles, telemetry and diagnostics pages. Feature flags for experimental functions.
- Preserve factory safeguards. Do not include torque-limit overrides, protection disablement, automatic on-connect motor commands, console-authentication changes, or unvalidated writes.

**Gate 2:** replay and unit tests pass; read-only hardware inventory confirmed by the user; tested settings restore correctly; unknown boards and firmware versions refuse writes; no writes at app startup.

### Phase 3 — Custom Race Management Display

**Goal:** editable, original, accessible dashboards with additional telemetry options, while retaining the original motor firmware.

- Determine whether telemetry alone can drive existing display screens; prefer a host-side telemetry integration where possible.
- Validate DWIN model and DGUS generation, screen dimensions, memory addressing, VP/SP mappings, fonts/assets and file format.
- Create an offline dashboard resource inspector and previewer. Do not derive an exact proprietary UI clone; design original layouts.
- Define original layouts: classic race data, endurance, rally, night, minimalist, diagnostic. Consider large gear indication, RPM, shift cues, lap/delta, speed, fuel, temperatures and warning flags when valid data are available.
- Establish a documented, bounded telemetry schema. Missing values should show unavailable; avoid substituting fabricated readings.
- Build and validate DWIN resources with confirmed tooling; use a display simulator or separate bench display for initial tests.
- Compare output structure to the archived stock package offline; confirm version and address compatibility.
- Any actual RMD update is a separately approved operation after a recovery path is demonstrated. Never experiment on the production wheel as the first test.

**Gate 3:** offline resource build is reproducible; telemetry/layout preview correct; confirmed device addressing; stock UI recovery verified on suitable test hardware before custom image deployment.

### Phase 4 — Stock update and recovery engineering

This phase can progress in parallel conceptually with Phases 2–3, but remains offline/read-only until earlier research gates are met.

- Document updater state machine and component targeting from evidence, including preconditions, failure handling and observable verification.
- Build *offline* stock package validator: strict variant allowlist, exact archived SHA-256, file size, version, source manifest and component mapping. Treat legacy MD5 only as vendor-format compatibility metadata.
- Model interrupted transfers, lost connections, unexpected responses and stale versions in a virtual device; never run a write test against the user's primary wheel merely to gather data.
- Identify legitimate vendor recovery paths and exact hardware/debug access using board documentation or actual hardware inspection by the owner. Determine which state is not present in vendor images before any replacement is attempted.
- Design a separate, opt-in updater with a dry-run presentation, explicit device/board/variant matching, stock-only package allowlist, and a deliberate confirmation step. Prefer vendor recovery for initial hardware testing; do not claim recovery merely because a reinstall button exists.
- Keep device authentication/signature checks intact. If unsupported firmware cannot be installed using authorized device workflows, stop custom flashing and focus on host-side features.

**Gate 4:** offline validator and state machine pass fault-injection tests; independent, board-specific recovery demonstrated on suitable test hardware; confirmed component identity; owner approves each real update. No custom image writes until the relevant component-specific gate is met.

### Phase 5 — Peripheral firmware, independently validated

Order by complexity and reversibility: separate bench shifter/rim, then pedals, then optional F1 module. Reorder if hardware evidence disagrees. OpenShifter is a related project for the VelocityOne Multi-Shift, not proven compatible with the Race's Shift image.

- Identify actual ICs and PCB revisions from non-powered hardware inspection; map interfaces and power requirements via reliable documentation.
- Establish exact target/toolchain, linker layout, calibration storage, watchdog, startup state, input debouncing and fail-safe behavior.
- Create original firmware implementations and host-side adapters using documented APIs and independently verified interoperability behavior.
- Start with isolated target boards or emulators and simulated inputs; validate baseline before feature work.
- Rim: buttons, paddles, encoders, LEDs, documented link behavior.
- Shifter: neutral detection, stable positions, input calibration, no false gear changes.
- Pedals: accurate scaling, calibration retention, disconnect detection, fault states and repeatability.
- Require stock and custom comparison, test reports, non-destructive rollback readiness and user approval for any installation.

**Gate 5 per component:** exact hardware target confirmed; repeatable builds; test fixture validation and fault handling; documented calibration and verified recovery; no regression against stock baseline on test hardware.

### Phase 6 — Wheelbase feasibility and architecture decision

Do not assume the WCH communication SoC directly closes the motor control loop. Determine whether a dedicated motor driver or secondary MCU owns current, position or velocity control. A new communication/controller layer may be sufficient and lower risk than motor firmware replacement.

Research paths:

| Path | Scope | Relative risk |
|---|---|---|
| A | Stock motor firmware + independent host tuner/telemetry | Lowest |
| B | Original communication firmware, existing proven motor-controller interface | High, after partition verified |
| C | OpenFFBoard architecture port or engineered controller replacement | Highest; hardware-dependent |

Compare OpenFFBoard interfaces, encoder support and motor-driver compatibility with independently identified hardware. Do not assume it is a drop-in image. Evaluate applicable licensing, maintainability, availability of a safe recovery process, hardware protection guarantees, firmware layout, and test equipment.

**Hard safety gate:** no experimental real-motor output until a qualified review has established and validated independent hardware power cutoff, emergency-stop behavior, watchdog, disconnect-to-safe-state, sensor fault handling, thermal/current protections, mechanical fixture and conservative operating limits. Keep factory limits and interlocks intact. Do not enable torque-limit overrides or speculative motor-control commands. Never rely on a software-only stop. Begin motor-related work in simulation, with no energized wheel; do not instruct an autonomous coding agent to perform powered motor tests.

A feasibility report recommending *not* to replace the motor firmware is a valid outcome if available evidence or safety infrastructure is inadequate.

**Gate 6:** documented processor partition and interfaces, comparative architecture decision, independent safety review and test plan. Full replacement is optional, subject to feasibility and separately approved testing.

## 5. Verification strategy

- Unit: parser round trips, invalid length/checksum, unknown reports, variant mismatch, range validation, version parsing, serialization.
- Property/fuzz: arbitrary bytes must not crash parser, hang, allocate unbounded memory, or become writes.
- Replay: fixtures representing normal enumeration, valid response, no response, disconnect, malformed and unexpected response.
- Simulator: deterministic state machine, virtual component identity, error injection, no real HID backend.
- Hardware: owner-supervised read-only tests first; separate documented permission for changes. Record board revision, firmware versions, tool version, outcomes and recovery readiness. A simulated test is never called a hardware test.
- Security: no machine secrets, serial numbers, logs or proprietary blob redistribution by default. No unsigned-update claim without device-side evidence. Preserve authentication and integrity expectations.
- Cross-platform: Windows 11 and supported Linux environments; record actual observed results, not merely successful builds.
- CI: lint, formatting, tests and offline analysis fixtures; no attached hardware required.

## 6. Dependencies and related projects

Links are starting points, not compatibility guarantees.

- OpenShifter: https://github.com/FilipNone/OpenShifter — related Turtle Beach Multi-Shift replacement firmware; contact maintainer or study documented interfaces subject to license.
- Linux wheel support matrix: https://github.com/JacKeTUs/linux-steering-wheels — tracks wheel support and driver references.
- Upstream USB/HID support commit: https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/commit/?id=53f7f7955a684e820bdd6bd6792c45c4b434f637 — standard HID PID driver registration for the Race.
- SimRig: https://github.com/Adiakys/SimRig — configuration utility to compare with the independent tuner.
- OpenFFBoard: https://github.com/Ultrawipf/OpenFFBoard — general FFB firmware/reference architecture; hardware compatibility not established.
- Vendor and chip documentation: resolve exact panel and MCU models before choosing SDK, toolchain or programmer. Do not guess target configuration from family-level strings.

## 7. Prioritized backlog

| Priority | Task | Done when |
|---|---|---|
| P0 | Hash and classify all archive artifacts | Verified manifest, reproducible local inspection |
| P0 | Establish hardware/evidence matrix | Known, inferred and unknown distinctly labeled |
| P0 | Inspect updater calls offline | Call graph and evidence references |
| P0 | Enumerate devices safely | Read-only interface information and replay fixtures |
| P1 | Decode standard HID input | Verified input parser or documented limitations |
| P1 | Trace vendor read-only queries | Typed parser and observed responses |
| P1 | Implement tuner CLI core | Mock/replay tests and local documentation |
| P1 | Investigate RMD resources offline | File map, panel identification status, preview path |
| P2 | Original dashboard resources | Reproducible validated build and safe test plan |
| P2 | Profile/configuration UX | Evidence-backed settings, backup/restore |
| P3 | Recovery validator/simulator | Failure tests and strict variant checks |
| P4 | Peripheral firmware feasibility | Per-board build and test plan |
| P5 | Base architecture feasibility | Processor partition and safety decision |

## 8. Project operating process

Each session: read `docs/STATUS.md`, inspect git status, select the next highest-priority unblocked task, work on one coherent change, run applicable tests, document new evidence and unresolved issues, and update STATUS.md with the next action. Never mark untested hardware behavior as working. Preserve user changes and avoid sweeping rewrites.

Release milestones are in [ROADMAP.md](../../ROADMAP.md). The list that stood here (v0.0.1 to v0.4+) is superseded by [decision 0002](../decisions/0002-staged-releases.md).

These are deliverable milestones, not calendar commitments. Later stages depend on hardware access and verified recovery. All unproven or unapproved physical tests remain blocked, not completed by assumption.
