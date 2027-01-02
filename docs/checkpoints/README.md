# Checkpoints

One file per checkpoint, so several people or agents can record work at the same time
without editing the same lines.

## Adding one

1. Create `docs/checkpoints/YYYY-MM-DD-<area>-<short-topic>.md` in the same branch as the
   work, for example `2027-01-04-protocol-usbpcap-converter.md`. Use an area from
   [the code map](../code-map.md#areas).
2. Use this shape:

   ```markdown
   # <Area> checkpoint — <what changed>

   Date: YYYY-MM-DD · Branch/PR: <link or branch name> · Author: <name or agent>

   - EV-NNN: <what was found, and its confidence>
   - Changed: <modules, tools or docs touched>
   - Verified: <N tests>, <archive check result>, <anything else run>
   - Open: <what is still unknown or unfinished>
   ```

3. Don't edit another checkpoint file except to fix a broken link. If a later finding
   corrects an earlier one, say so in your new file and in a new evidence row.
4. Update [`STATUS.md`](../STATUS.md) only if the current state changed: a gate, a
   blocker, the P1 list or the "Last verified" counts.

## Existing files

- [2026-12-29 to 2026-12-30: Phase 0 through component peripheral inventories](2026-12-30-phase0-to-component-peripherals.md)
  (the original single-file session log, moved here)
- [2026-12-30: docs, guidance for parallel contributors and agents](2026-12-30-docs-multi-contributor-guide.md)
- [2026-12-30: ARM USB command path, driver architecture and twin descriptor handlers](2026-12-30-arm-usb-command-path.md)
- [2026-12-30: docs, staged release roadmap](2026-12-30-docs-staged-release-roadmap.md)
- [2026-12-30: CI, Python 3.10 and docs checks](2026-12-30-ci-python310-and-docs-checks.md)
- [2026-12-30: protocol, USB capture converter and capture runbook](2026-12-30-protocol-usbpcap-converter.md)
- [2026-12-30: protocol, Tuner report layouts and evidence corrections](2026-12-30-protocol-tuner-static-layouts.md)
- [2026-12-30: protocol, input report decoder and read-only reader](2026-12-30-protocol-race-report-reader.md)
- [2026-12-30: cli, installed versions in info](2026-12-30-cli-info-versions.md)
- [2026-12-30: cli, wheel health checks in doctor](2026-12-30-cli-doctor-health.md)
- [2026-12-30: cli, live input monitor](2026-12-30-cli-live-monitor.md)
- [2026-12-30: display, demo dashboard dependency and archive path](2026-12-30-display-demo-pillow-archive.md)
- [2026-12-30: protocol, controls confirmed on the wheel](2026-12-30-protocol-confirmed-controls.md)
- [2026-12-30: docs, write path design and no-write tripwire](2026-12-30-docs-write-path-design.md)
- [2026-12-30: cli, dash preview and Linux support](2026-12-30-cli-preview-and-linux.md)
- [2026-12-30: cli, setting changes in monitor and the wheel test list](2026-12-30-cli-monitor-settings.md)
- [2026-12-30: protocol, panel dials and the K-Drive button](2026-12-30-protocol-panel-dials.md)
- [2026-12-30: tuner, stock firmware update sequence](2026-12-30-tuner-update-sequence.md)
- [2026-12-30: native, the four base images](2026-12-30-native-base-parts.md)
- [2026-12-30: tuner, the complete write command set](2026-12-30-tuner-write-protocol.md)
- [2026-12-30: reconciliation audit and the offline updater simulator](2026-12-30-protocol-reconciliation-and-updater-sim.md)
- [2026-12-30: cli, the companion web app (T3)](2026-12-30-cli-companion-app.md)
- [2026-12-30: native, the panel input pipeline (T2, in progress)](2026-12-30-native-menu-panel-handling.md)
- [2026-12-30: docs, Race hardware and recovery research](2026-12-30-docs-hardware-recovery.md)
- [2026-12-30: protocol, W1 inter-MCU bus topology](2026-12-30-protocol-bus-topology.md)
- [2026-12-30: docs, W2 build path and flash layout](2026-12-30-docs-firmware-build.md)
- [2026-12-30: protocol, W3 ARM semantics](2026-12-30-protocol-arm-semantics.md)
- [2026-12-30: firmware, W4 other images](2026-12-30-protocol-other-images.md)
- [2026-12-30: firmware, W5 variants](2026-12-30-archive-variants.md)
- [2026-12-30: tuner, W6 Tuner app map](2026-12-30-tuner-app-map.md)
- [2026-12-30: display, W7 VP map](2026-12-30-display-vp-map.md)
- [2026-12-30: protocol, USART3 frames and state-struct join](2026-12-30-protocol-usart3-frames.md)
- [2026-12-30: protocol, USART2 bridge and $Z sub-parser](2026-12-30-protocol-usart2-bridge.md)
- [2026-12-30: tuner, live walk with device connected](2026-12-30-tuner-live-walk.md)
- [2026-12-30: protocol, panel press confirmation (live)](2026-12-30-protocol-panel-press-live.md)
- [2026-12-30: protocol, 0x3680 header from the .data initializer](2026-12-30-protocol-frame-header-from-data-init.md)
- [2026-12-30: protocol, USART3 RX handler and 55-byte composite frame](2026-12-30-protocol-usart3-rx-handler.md)
- [2026-12-30: protocol, CH58x radio UART protocol](2026-12-30-protocol-ch58x-uart-protocol.md)
- [2026-12-30: protocol, 0x123 family in the pedals firmware](2026-12-30-protocol-pedals-0x123-family.md)
- [2026-12-30: protocol, D1-D3 / POWER / K-DRIVE live session](2026-12-30-protocol-dials-power-live.md)
- [2026-12-30: firmware, the update path re-read and the first patch](2026-12-30-firmware-update-path-and-first-patch.md)
- [2026-12-30: firmware, our own panel program and the open firmware plan](2026-12-30-firmware-open-panel.md)
- [2026-12-30: firmware, our own main program, controls only](2026-12-30-firmware-open-main.md)
- [2026-12-30: firmware, force feedback in our main program](2026-12-30-firmware-open-main-force.md)
- [2026-12-30: firmware, menus and settings in our main program](2026-12-30-firmware-open-main-menus.md)
- [2026-12-30: cli, open-firmware settings in the companion](2026-12-30-cli-companion-settings.md)
- [2026-12-30: firmware, kerb hit in the simulated motor chip](2026-12-30-firmware-motor-bench.md)
- [2026-12-30: firmware, wall hit in the simulated motor chip](2026-12-30-firmware-wall-hit.md)
- [2026-12-30: firmware, recording BeamNG force to catch a shut-off](2026-12-30-firmware-beamng-recording.md)
- [2026-12-31: firmware, screen mode, button binds and the power button](2026-12-31-firmware-screen-mode-and-binds.md)
- [2026-12-31: firmware, updates that go wrong](2026-12-31-firmware-failed-updates.md)
- [2026-12-31: firmware, methods taken from Ferrite](2026-12-31-firmware-ferrite-methods.md)
- [2026-12-31: firmware, install and return tool](2026-12-31-firmware-install-tool.md)
- [2026-12-31: firmware, our main program with the stock panel](2026-12-31-firmware-stock-panel.md)
- [2026-12-31: firmware, virtual wheel and project clean-up](2026-12-31-firmware-virtual-wheel.md)
- [2026-12-31: firmware, updates on the virtual wheel](2026-12-31-firmware-virtual-updates.md)
- [2026-12-31: firmware, the app recognises our firmware](2026-12-31-firmware-recognition.md)
- [2026-12-31: firmware, drives, update faults and a faster virtual wheel](2026-12-31-firmware-drives.md)
- [2026-12-31: ci, audit of our tests](2026-12-31-ci-test-audit.md)
- [2026-12-31: firmware, the control panel on a computer's USB port](2026-12-31-firmware-panel-usb.md)
- [2026-12-31: native, every stock function listed](2026-12-31-native-stock-functions.md)
- [2026-12-31: cli, media keys and spare buttons in the companion](2026-12-31-cli-companion-media-keys.md)
- [2026-12-31: docs, a read-only backup instead of a spare wheel](2026-12-31-docs-read-only-backup.md)
- [2026-12-31: protocol, update mode entered and left by hand](2026-12-31-protocol-update-mode-by-hand.md)
- [2026-12-31: firmware, stock runs on the virtual wheel](2026-12-31-firmware-stock-on-the-virtual-wheel.md)
- [2026-12-31: firmware, the install tool with the real stock programs](2026-12-31-firmware-install-with-real-stock.md)
- [2027-01-01: firmware, stock's motor and radio programs run, and the list before the first flash](2027-01-01-firmware-stock-motor-and-radio.md)
- [2027-01-01: firmware, the motor stand-in against stock, the rim's program, and a dial bug](2027-01-01-firmware-motor-strength.md)
- [2027-01-01: display, the wheel's own pages drawn, and a wrong rotation number](2027-01-01-display-real-pages.md)
- [2026-12-31: tuner, three older packages searched for the loader](2026-12-31-tuner-old-packages.md)
- [2027-01-01: firmware, the build for the first install](2027-01-01-firmware-first-install-build.md)
- [2027-01-01: protocol, a stock reinstall recorded](2027-01-01-protocol-recorded-stock-reinstall.md)
- [2027-01-01: firmware, our tool wrote to the real wheel](2027-01-01-firmware-stock-with-our-tool.md)
- [2027-01-01: firmware, the install tool hears the wheel](2027-01-01-firmware-tool-hears-the-wheel.md)
- [2027-01-01: firmware, USB fix, truer force and a look of our own](2027-01-01-firmware-usb-force-and-screen.md)
- [2027-01-01: firmware, our own radio program](2027-01-01-firmware-own-radio.md)
- [2027-01-01: firmware, our own rim program](2027-01-01-firmware-own-rim.md)
- [2027-01-01: firmware, our own pedals program](2027-01-01-firmware-own-pedals.md)
- [2027-01-01: firmware, our own motor program](2027-01-01-firmware-own-motor.md)
- [2027-01-01: firmware, rim color and the way to a release](2027-01-01-firmware-rim-color-and-release.md)
- [2027-01-01: firmware, what stands between us and a release](2027-01-01-firmware-release-blockers.md)
- [2027-01-01: our pedals program from the app, and how the rim is updated](2027-01-01-cli-pedals-from-the-app.md)
- [2027-01-01: the panel program from the app](2027-01-01-cli-panel-from-the-app.md)
- [2027-01-01: the app as a Windows program](2027-01-01-cli-a-windows-program.md)
- [2027-01-02: 0.1.5, force detail](2027-01-02-firmware-force-detail.md)
- [2027-01-02: installing in the app's own window](2027-01-02-cli-install-in-one-window.md)
- [2027-01-02: updating a wheel that says nothing](2027-01-02-cli-silent-wheel.md)
- [2027-01-02: Part Two recorded on the real wheel](2027-01-02-firmware-part-two-recorded.md)
- [2027-01-02: a refused radio erase](2027-01-02-cli-refused-radio.md)
- [2027-01-01: 0.1.4, stock's USB number and the weak force](2027-01-01-firmware-stock-number-and-force.md)
- [2027-01-01: BeamNG knows our wheel](2027-01-01-cli-beamng-setup.md)
- [2027-01-01: the app, and a test release](2027-01-01-cli-test-release.md)
- [2027-01-01: firmware, one file with everything](2027-01-01-firmware-one-file.md)
- [2027-01-01: docs, front page and tidy docs](2027-01-01-docs-front-page.md)
