# Changelog

Add one line per change under **Unreleased**, in the section for your area (see
[the code map](docs/code-map.md#areas)). Sections are cut into a version at release.

## Unreleased

## 0.1.0 — Read-only companion

See what your wheel is doing, without changing anything on it.

- `info`, `doctor` and `monitor` read versions, health, steering, pedals, buttons, and profile and setting changes.
- `dash preview` draws dash skin pages to an image.
- Tested on a real PC/Xbox wheel on Windows. Linux passes automated tests but has **not** been tried with a real wheel. The shifter is untested.
- There is no way to write to the wheel: no settings changes, no firmware updates.

### display

- `tools/dashboard/build_demo.py` uses the configured archive and takes `--archive`, `--embedded` and `--out`; Pillow is now the `dashboard` extra (decision 0004).
- DGUS show and initialization catalogs with decoded fields for every control type (`dgus_catalog`).
- Per-page widget inventory joined with text defaults (`dgus_pages`).
- Icon library record index and bounded JPEG normalization for local viewing copies (`dgus_icl`).
- Icon reference audit against local libraries (`dgus_bindings`).
- Encoders that author show, initialization and icon-library packages, plus a demo build (`dashboard`, `tools/dashboard/build_demo.py`). Checked by the repository parsers only; no device writes.

### tuner

- Extraction of the named RMD resources from a locally supplied Tuner assembly (`tuner_assets`).

### native

- QingKe Xwchc memory-operation decoder (`xwchc`) and a separate Ghidra QingKe language with headless scripts (`tools/native-analysis/`).

### protocol

- Confirmed what the panel dials and the K-Drive button do, and decoded the button-mapping codes (EV-089 to EV-091).
- Recorded that a short press of the power button is not reported, and what the wheel's own mapping menu can assign (EV-084, EV-085).
- `devices`, `info`, `doctor` and `monitor` work on Linux through read-only hidraw (`hid_linux`); not yet run on a wheel there.
- Steering, pedals, paddles and most buttons confirmed on a real wheel (EV-079 to EV-082); controls the wheel reports twice are named once in `monitor`.
- Input report decoder for controls and device state (`race_reports`) and a read-only wheel reader (`wheel`, `hid_windows`); the HID inspector tools now share that code.
- Report layouts for controls, device state and profiles read from the stock Tuner (EV-074 to EV-078); installed base version and heartbeat offsets corrected (EV-073, EV-074); capture runbook no longer calls opening the Tuner read-only, drops the firmware page and works without Wireshark.
- Converter from USBPcap (Windows) and usbmon (Linux) pcap/pcapng captures to the JSONL container, keeping one device's interrupt and HID report traffic (`usb_capture`); container fields for endpoint, transfer type and SETUP packet; capture plan rewritten as an owner runbook.
- ARM USB command path mapped statically: receive/dispatcher/main-loop functions and the device-state record accesses (evidence EV-070).
- Read-timeout option for the read-only input collector (`tools/hid-inspector/read_input.py`).

### ci

- CI tests Python 3.10 (the declared minimum), 3.12 and 3.14; runs once per pull request; Dependabot keeps the pinned actions current; docs checks for STATUS shape, checkpoint names and index, and new evidence rows.

### cli

- `monitor` shows profile and setting changes made on the wheel, by name.
- `capture convert` runs the USBPcap and usbmon converter.
- `dash preview` draws a page of a dash skin package to an image, offline (`skin_preview`).
- `monitor` shows steering, pedals, paddles and buttons live, as percentages, raw values or JSON lines. It only listens.
- `doctor` checks the wheel's USB mode, input access and versions, prints text by default, and treats the firmware archive as optional unless one is configured.
- `info` shows the base, display, pedals and shifter versions the wheel reports. It prints text by default; use `--json` for the full record.

### archive

- On Python 3.10, a found `config.local.toml` is reported as ignored instead of skipped silently.

### docs

- Proposed design for a single allowlisted write path (decision 0003), a CI tripwire for device write APIs, and `SECURITY.md` for private safety reports.
- Roadmap rewritten as staged releases toward presets, dash skins, game telemetry, LEDs and our own updater, with v0.1 as a read-only companion (decision 0002); STATUS priorities and hardware matrix updated to match.
- Split the single STATUS log into a one-page snapshot plus one file per checkpoint under `docs/checkpoints/`.
- Contributor and agent guidance for parallel work: claiming, branch names, evidence IDs and pull requests; code map; `CLAUDE.md` pointing to `AGENTS.md`; issue template.
- Test that evidence IDs are unique and well formed.

## 0.0.1 — Developer preview

- Offline archive inventory, SHA-256 verification, and image comparison and inspection.
- Windows read-only device enumeration and HID capability tools.
- JSONL capture decoding and synthetic, input-only replay.
- Optional .NET metadata, instruction-aware literal references, and static call-site inspection.
- Evidence register, hardware matrix, roadmap, and safety and recovery boundaries.

No supported device writes, custom firmware installation, or verified Tuner transaction replay.
