# Changelog

Add one line per change under **Unreleased**, in the section for your area (see
[the code map](docs/code-map.md#areas)). Sections are cut into a version at release.

## Unreleased

### display

- `tools/dashboard/build_demo.py` uses the configured archive and takes `--archive`, `--embedded` and `--out`; Pillow is now the `dashboard` extra (decision 0004).
- DGUS show and initialization catalogs with decoded fields for every control type (`dgus_catalog`).
- Per-page widget inventory joined with text defaults (`dgus_pages`).
- Icon library record index and bounded JPEG normalization for local viewing copies (`dgus_icl`).
- Icon reference audit against local libraries (`dgus_bindings`).
- Encoders that author show, initialization and icon-library packages, plus a demo build (`dashboard`, `tools/dashboard/build_demo.py`). Checked by the repository parsers only; no device writes.
- One file with everything we make, `.ovfw` (`openvelocity.package`, `tools/make_package.py`), and a writer for the screen part, in simulation only.
- Our own look for the wheel's screen, and a picture-library writer that matches the maker's files byte for byte (`tools/dashboard/build_skin.py`).

### tuner

- Extraction of the named RMD resources from a locally supplied Tuner assembly (`tuner_assets`).

### native

- Every function of the stock programs is listed in our own words (`docs/firmware/functions/`), and PC 1.92 is compared with PS5 0.14. `tools/native-analysis/functions.py` makes and compares the lists; the QingKe language now also builds on Linux.
- Two base images decompiled for the first time: the likely motor controller and the likely control panel (EV-095, EV-096). `SeedArmImage` takes any STM32 flash base and seeds the interrupt handlers.
- QingKe Xwchc memory-operation decoder (`xwchc`) and a separate Ghidra QingKe language with headless scripts (`tools/native-analysis/`).

### firmware

- Our main program sends the rim its light color and switches it off with the wheel, with the same messages as stock. Version 0.1.3. Simulation only.
- Our own motor program (`openfw/motor`), **for simulation only**: gives stock's force next to stock's own program, lets go when something fails, and with it all six chips run our programs on the virtual wheel.
- Our own program for the pedals, in simulation only (`openfw/pedals/`), compared with stock's (`vwheel/pedals_runs.py`). The maker's own pedals loader runs on the simulated chip, installs our program and puts stock's back.
- The simulated flash forgot to clear its start bit, so a second erase could hit the page before (RM0008).
- Our own program for the standard rim's chip, in simulation only (`openfw/rim/`), compared with stock's (`vwheel/rim_runs.py`). Base and rim share one radio driver (`openfw/air/`), and the simulated rim has a USB plug.
- Our own program for the radio chip, in simulation only (`openfw/radio/`), compared with stock's message by message (`vwheel/radio_runs.py`). The simulated chip's ports 2 and 3 had wrong interrupt numbers; fixed.
- The install tool can reach a real wheel (`real_link`, decision 0012): main chip only, approved files only, dry run unless the owner types a sentence. It has put stock over stock on the owner's wheel (EV-344), then our 0.1.0, then stock again (EV-347, EV-349). It writes at the stock Tuner's pace. It can also put on stock with V9.92 on the dash, one byte changed, to see whether the wheel takes a changed program (EV-345).
- The checker for a recorded update and the simulated loader follow what the wheel's loader answers, a second time after an erase (EV-341). The install tool waits for that, and hears the wheel through the USB recorder (`cable.py`).
- Our main program lets go of the wheel before it enters update mode. Stock keeps its force until the chip restarts.
- The dash shows the right wheel rotation. It would have read 983400 instead of 900 (EV-247).
- `vwheel/screen.py` draws the wheel's own pages with what our program sends, from the owner's private files.
- `update_recording` compares a recorded stock update with what our tool would send. Install guide and a proposed safety review (decision 0012).
- One click of a rim dial is one step in the menu and one key press. The rim repeats each click in about ten messages and we counted them all (EV-245).
- Stock's motor, radio and rim programs run on simulated chips (`stock-motor`, `stock-radio`, `stock-rim`).
- The motor stand-in pushes as stock's own motor program does, with its curve, smoothing and sliders. `motor_bench` no longer counts time ten times too slowly.
- A game's force reaches the motor chip sooner: 2 ms at worst instead of 5.6 (stock 1.1), in simulation.
- `vwheel.drives --stock` plays every drive on the real stock program next to ours.
- The install tool takes a virtual wheel from the real stock programs to ours and back, also after a power cut (`vwheel.install --stock`). It reads stock's version over USB.
- When the wheel never answers, the install tool says so and sends you to the stock Tuner.
- Virtual wheel: stock's saves to flash work, and its waits last as long as they should. Stock now takes about 4 s to start.
- The install tool and the simulations name the right way into update mode: hold View while plugging in USB, not Menu and View.
- Stock's main and panel programs run on the virtual wheel, also after a simulated update from ours (`stock-*` scenarios, needs a private file).
- Our power button follows stock's real times: button 36 after 0.25 s, off after 3 s.
- Our main program describes itself in read-only USB report `0x50` (decision 0009).
- A virtual wheel runs our panel and main programs together, with timed serial, flash and USB, a motor and supply model, and results that say what they rest on (`python -m openvelocity.vwheel`).
- The install tool saves and returns settings, checks which build started, shows what it would do, and writes a report. `python -m openvelocity.vwheel.install` plays it against the virtual wheel. Simulation only.
- 22 driving scenarios on the virtual wheel, with force graphs, a replaying dashboard and a comparison of two builds (`python -m openvelocity.vwheel.drives`). It can also play a BeamNG recording.
- The virtual wheel tries 16 update failures for each guess about the loader (`python -m openvelocity.vwheel.faults`), shows which instructions ran (`--coverage`), and runs about 2.7 times faster.
- `tools/mutate.py` plants bugs and reports which ones the tests miss.
- The offline interpreter is checked against Unicorn and refuses instructions it used to mistake for others (decision 0008).
- Our main program runs with the stock panel program in simulation, wired and by radio (`tests/test_wheel_together.py`). Stock shortens toggle switches in its main chip, so ours can follow their real position (EV-199).
- A tool that installs our main program and puts stock back, on a simulated wheel only (`python -m openvelocity.installer`). It writes only the main chip, needs a checked stock copy first, and picks up an interrupted update.
- Methods taken from the Ferrite project (`docs/methods.md`): numbered rules with a test for each, a check of what the compiled programs can write and how much stack they need (`openfw/check.py`), and random use of the simulated wheel that shrinks failures (`tests/monkey.py`).
- `tools/beamng/record.py` records BeamNG's force next to the wheel's reports, to catch a shut-off. It only listens to the wheel.
- The simulated motor chip runs the stock force code on a kerb hit and a wall hit (`python -m openvelocity.motor_bench`); the offline interpreter gained single-precision instructions.
- The open main firmware checks itself at every start and goes back to the loader if a block is damaged. The update model tries a power cut and a lost packet at every step, for each guess about the loader (`python -m openvelocity.updater_sim`).
- Open main firmware: 16 button binds with short and long presses (game buttons, spare buttons, media keys), and screen mode latched by a long press, a double press or a toggle switch, with accept and back. The power button now has stock's timing and no longer cuts the force. Settings format version 2. Simulation only.
- Menus on the wheel's screen in the open main firmware: SELECT switches the D-pad and second dial between screen and game, with seven settings, four profiles and bindable menu controls. Simulation only.
- One settings format for the wheel, USB and the app (`settings`, decision 0007), saved safely against power loss.
- Habits borrowed from other open wheel firmware: force only rises gradually, holding POWER cuts it, endless effects and the USB idle rate are handled.
- Force feedback and end stops in the open main-chip firmware. In simulation the stock motor program ends up with the same effects as with stock.
- Open main-chip firmware written from scratch, controls only (`openfw/main`). A USB game controller for PCs; in simulation its buttons and steering match stock.
- Open control-panel firmware written from scratch (`openfw/panel`). In simulation its reports match stock.
- The panel plugged straight into a PC did not show up, though its stock program always starts a USB joystick (EV-300, EV-301).
- Plan for open firmware on every chip, motor controller included, with the safety rules unchanged (decision 0006).
- First custom patch, the SELECT latch: SELECT on the main dash hands the D-pad to the wheel's screen. Tested in simulation only (`tools/firmware-patch`).
- Patch tool that only accepts the exact stock file, never touches the motor controller or radio, and proves nothing else changed (`fwpatch`).
- Offline Thumb interpreter for testing patches against real firmware code (`thumb_sim`).
- Updater simulator rebuilt with corrected packets; update plans refuse the motor controller and always rewrite the main chip (`updater_sim`).
- Notes on each firmware image are now tracked (`docs/firmware`).

### protocol

- Device paths on Windows are masked for real: the mask looked for a backslash where Windows writes `#` (`hid_windows`).
- Offline updater simulator (`updater_sim`): deterministic virtual wheel, strict stock package validation, tag-targeted four-part sequence and a fault matrix (interrupted, missing block, wrong variant, disconnect, verify fail).- Complete static decode of every Tuner→wheel write command (profile write, slot select, calibrations, reset, shift mode, boot mode `67 64`, shifter file blocks, erase/firmware blocks, and the report-`0x24` DGUS display bridge) (`tools/tuner-il`).

- Stock base update sequence read from the Tuner: four image parts, boot mode, block format (EV-093, EV-094). Nothing is sent.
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

- The slow firmware tests run once instead of on three Python versions, and not at all when a pull request only changes documents. The app's own tests run on the oldest (3.10) and newest (3.14) Python only.
- Checks on `main` work again: GCC 13 on Ubuntu returns from a function in a form `openfw/check.py` took for a jump through a pointer, and the suite had outgrown its 10 minutes. The virtual wheel has its own job.
- CI tests Python 3.10 (the declared minimum), 3.12 and 3.14; runs once per pull request; Dependabot keeps the pinned actions current; docs checks for STATUS shape, checkpoint names and index, and new evidence rows.

### cli

- The app is a Windows program, `OpenVelocity.exe`, with a window of its own for the pages and one for installs. No browser, server, command window or installed Python (decision 0017).
- The companion has three pages: Live, Settings and Firmware. It can install our main program or put stock back through the install tool's own window, change the settings of a wheel that runs ours, and finds the wheel again by itself (decision 0016). `tools/make_release.py` makes a folder that starts with a double click.
- The companion's live controls show our firmware's media keys and name its spare buttons (SPARE1 to SPARE16). On Windows it reads the media keys from their own device path, and a failure there leaves the controls showing. Listens only; not yet tried on a wheel.
- The app recognises our firmware before it touches its settings, and never asks a stock wheel anything (`identity`, decision 0009). `info` and `doctor` name it.
- Settings page for the open firmware in `openvelocity companion --simulate`, on a simulated wheel only.
- Fixed the companion's live controls, which never appeared with a wheel connected.
- `openvelocity companion`: local web app with versions, live controls, setting changes, health and dash preview — reads only (`companion.py`).
- `monitor` shows profile and setting changes made on the wheel, by name.
- `capture convert` runs the USBPcap and usbmon converter.
- `dash preview` draws a page of a dash skin package to an image, offline (`skin_preview`).
- `monitor` shows steering, pedals, paddles and buttons live, as percentages, raw values or JSON lines. It only listens.
- `doctor` checks the wheel's USB mode, input access and versions, prints text by default, and treats the firmware archive as optional unless one is configured.
- `info` shows the base, display, pedals and shifter versions the wheel reports. It prints text by default; use `--json` for the full record.

### archive

- On Python 3.10, a found `config.local.toml` is reported as ignored instead of skipped silently.

### docs

- The front page says what has been proven on a real wheel, and has to be kept up to date.
- New front page with the Discord link, a start page for the docs grouped by reader, a [tools guide](docs/using-the-tools.md), and closed plans moved to `docs/history/`.
- One task list, an assumption register, a list of superseded beliefs and an audit of contradictions; agent and contributor rules rewritten.
- The next release needs both custom firmware and a companion app (decision 0005); roadmap and priorities now put firmware groundwork first.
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
