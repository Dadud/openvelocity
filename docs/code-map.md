# Code map

Where each part of OpenVelocity lives, grouped by area. Use the area name in branch names,
checkpoint file names and issue titles, so parallel work is easy to tell apart.

## Areas

| Area | What it covers | Code | Tests | Main docs |
|---|---|---|---|---|
| `archive` | Private firmware archive: manifest parsing, hash verification, inventory | `src/openvelocity/inventory.py`, `config.py`, `tools/inventory/` | `test_inventory.py` | [firmware-map](firmware-map.md) |
| `image` | Offline firmware image inspection: entropy, strings, vector tables, RISC-V jumps, byte compare | `src/openvelocity/image_inspector.py`, `tools/image-inspector/` | `test_image_inspector.py` | [firmware-map](firmware-map.md) |
| `native` | Ghidra-based decompilation of base, rim, pedals and shifter; QingKe Xwchc decoding | `src/openvelocity/xwchc.py`, `tools/native-analysis/` | `test_xwchc.py`, `test_native_functions.py` | [wheel-ui-analysis](wheel-ui-analysis.md), [native-analysis README](../tools/native-analysis/README.md) |
| `tuner` | Static .NET analysis of the Tuner app: metadata, literal xrefs, call sites, embedded resources | `src/openvelocity/netmeta.py`, `tuner_assets.py` | `test_netmeta.py`, `test_tuner_assets.py` | [wheel-ui-analysis](wheel-ui-analysis.md) |
| `protocol` | Windows device enumeration, cached HID caps, capture container, USBPcap/usbmon converter, input report decoder, read-only wheel reader, synthetic replay | `src/openvelocity/devices.py`, `race_reports.py`, `wheel.py`, `hid_windows.py`, `hid_linux.py`, `capture.py`, `usb_capture.py`, `cable.py` (hears a wheel live through USBPcap), `replay.py`, `tools/hid-inspector/`, `tools/capture-decoder/`, `fixtures/` | `test_devices.py`, `test_race_reports.py`, `test_wheel.py`, `test_hid_linux.py`, `test_hid_windows.py`, `test_capture.py`, `test_usb_capture.py`, `test_replay.py` | [capture plan](protocol/capture-plan.md), [report layouts](protocol/tuner-report-layouts.md), [no-reboot capture](protocol/windows-no-reboot.md), [hardware matrix](hardware-matrix.md) |
| `display` | RMD display (DWIN DGUS) resources: show/init catalogs, page inventory, icon libraries, bindings, authored dashboard packages | `src/openvelocity/dgus_catalog.py`, `dgus_pages.py`, `dgus_icl.py`, `dgus_bindings.py`, `dashboard.py`, `skin_preview.py`, `tools/dashboard/` | `test_dgus_*.py`, `test_dashboard.py`, `test_skin_preview.py` | [wheel-ui-analysis](wheel-ui-analysis.md) |
| `telemetry` | Game telemetry readers and the shared telemetry schema (no code yet; first target BeamNG OutGauge, after v1) | `src/openvelocity/telemetry/` (planned) | `test_telemetry_*.py` (planned) | [roadmap](../ROADMAP.md) |
| `firmware` | Our own open firmware, stock patches, patch tool, offline Thumb interpreter, update model. No device access but `real_link.py` | `openfw/`, `src/openvelocity/fwpatch.py`, `motor_bench.py`, `settings.py`, `thumb_sim.py`, `riscv_sim.py`, `updater_sim.py`, `installer.py`, `real_link.py` (**the only file that can write to a wheel**, decision 0012), `vwheel/` (the virtual wheel), `tools/firmware-patch/`, `tools/mutate.py`, `tools/beamng/` | `test_real_link.py`, `test_panel_firmware.py`, `test_main_firmware.py`, `test_main_force.py`, `test_main_menu.py`, `test_controls.py`, `test_main_monkey.py`, `test_firmware_checks.py`, `test_fwpatch.py`, `test_thumb_sim.py`, `test_motor_bench.py`, `test_updater_sim.py`, `test_installer.py`, `test_wheel_together.py`, `test_vwheel.py`, `test_vwheel_stock.py`, `test_own_radio.py`, `test_own_rim.py`, `test_own_pedals.py`, `test_own_motor.py`, `test_mutate.py`, `test_thumb_sim_oracle.py` | [plan](open-firmware-plan.md), [methods](methods.md), [fidelity](simulation/fidelity.md), [rules](../openfw/RULES.md), [update sequence](protocol/firmware-update.md), [firmware patches](../tools/firmware-patch/README.md) |
| `cli` | The `openvelocity` command and its subcommands | `src/openvelocity/cli.py`, `companion.py`, `companion_page.py`, `updates.py`, `update_window.py`, `desktop.py`, `desktop_page.py`, `open_wheel.py`, `tools/build_app.py`, `tools/desktop/`, `tools/make_release.py`, `identity.py`, `__main__.py`, `wheel_info.py`, `health.py`, `monitor.py` | `test_cli.py`, `test_companion.py`, `test_desktop.py`, `test_companion_settings.py`, `test_updates.py`, `test_identity.py`, `test_wheel_info.py`, `test_health.py`, `test_monitor.py`, `test_open_reports.py` | [README](../README.md) |
| `docs` | Process and project docs | `docs/`, `README.md`, `CONTRIBUTING.md`, `AGENTS.md` | `test_docs.py` | [documentation start page](README.md) |
| `ci` | GitHub Actions and packaging | `.github/`, `pyproject.toml` | — | — |

## Shared files that many changes touch

These are where parallel branches are most likely to collide. Keep edits to them small and
follow the rule in each row.

| File | Rule |
|---|---|
| `docs/evidence.tsv` | Append rows only; never rewrite merged rows. See [CONTRIBUTING](../CONTRIBUTING.md#evidence-ids). |
| `docs/STATUS.md` | Snapshot only. Update it when the current state changes, not for every checkpoint. |
| `src/openvelocity/cli.py` | One subcommand per change. Put the logic in its own module and keep `cli.py` to argument wiring. |
| `docs/backlog.md` | The only task list. Change your own item only. |
| `docs/assumptions.md`, `docs/superseded.md` | Add rows; change a row only when evidence changes it. |
| `CHANGELOG.md` | Add one line under **Unreleased** in the section for your area. |
| `tests/conftest.py` | Add new shared fixtures at the end; prefer fixtures local to your test file. |

## Running modules directly

The `display` and `tuner` modules that aren't in the CLI yet can be run as modules. Each
takes `--help`:

```sh
python -m openvelocity.dgus_catalog --help    # show + initialization file catalog
python -m openvelocity.dgus_pages --help      # per-page inventory from a catalog JSON
python -m openvelocity.dgus_icl --help        # icon library records, optional JPEG export
python -m openvelocity.dgus_bindings --help   # which icon references resolve
python -m openvelocity.tuner_assets --help    # extract embedded RMD resources
python -m openvelocity.usb_capture --help     # USBPcap/usbmon capture -> JSONL (protocol)
```

`python -m openvelocity.vwheel generated/openfw stock-start stock-controls stock-panel panel-left stock-force stock-install stock-motor stock-radio stock-rim --stock FILE --rim RIMFILE`
`python -m openvelocity.vwheel generated/openfw own-radio own-radio-rim own-radio-compare own-rim own-rim-plug own-rim-compare own-pedals own-pedals-compare own-pedals-install own-pedals-back own-motor own-motor-trouble own-motor-compare own-wheel --stock FILE --rim RIMFILE --pedals PEDALSFILE` runs our radio, rim, pedals and motor programs, with ours and next to stock's
`python -m openvelocity.update_recording CAPTURE.pcap STOCK_FILE` compares a recorded stock update with our plan ([install guide](install-guide.md))
`python -m openvelocity.screen_recording CAPTURE.pcap TUNER_FILES` does the same for the Tuner's screen update ([decision 0013](decisions/0013-screen-write.md))
`python -m openvelocity.vwheel.install generated/openfw --stock FILE --real-tool` rehearses the install guide with the command for a real wheel
`python -m openvelocity.vwheel.pedals_install generated/openfw --pedals PEDALSFILE` does the same for the pedals, with the maker's own loader
`python -m openvelocity.vwheel.screen generated/openfw ASSETS` draws the page our program shows; ASSETS comes from `openvelocity.tuner_assets`
runs the stock programs on the virtual wheel. PyPy runs it three to four times faster.

They read local, locally authorized files only. Keep their output under `generated/`,
which is gitignored.

`tools/dashboard/build_skin.py --archive FOLDER OUT` draws our own look for the wheel's screen and packs it (EV-355). It needs Pillow and the font Inter.
`tools/make_package.py BUILD OUT.ovfw` makes the [one file with everything](firmware-package.md), and `python -m openvelocity.package FILE` looks into it.
`python -m openvelocity.vwheel.screen_install FILE.ovfw --archive DIR` writes the screen part on the virtual wheel, through stock's main program (EV-356). On a real wheel the app does it with `real_link.py --part screen-pictures` and `screen-pages` (`ScreenLink`, EV-398).
`tools/dashboard/build_demo.py` builds the demo dashboard. It needs Pillow
(`python -m pip install -e '.[dashboard]'`) and finds the archive the usual way:
`--archive`, `OPENVELOCITY_ARCHIVE` or `config.local.toml`. `--embedded` and `--out` change
the other two folders.
