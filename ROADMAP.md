# Roadmap

OpenVelocity's long-term goal is an open companion app and, step by step, open firmware for
the original PC/Xbox VelocityOne Race. That covers easy presets, better force-feedback
tuning, custom dash skins, automatic game support, rim LED and RPM-gauge colors, clearer
on-device settings navigation, and eventually flashing the wheel from our own app.

**The next public release has both a companion app and custom firmware** that runs on the
wheel. Until then there are no releases, only milestones on `main`
([decision 0005](docs/decisions/0005-release-needs-firmware-and-app.md)). Each step that
touches the wheel still waits for the evidence and recovery gates in the
[detailed roadmap](docs/VelocityOne_Race_Roadmap.md#4-roadmap-with-completion-gates).

## Principles

- **Firmware and app together.** Work that doesn't move one of them toward the first release waits.
- **Read before write.** No setting is written until a capture shows how the stock Tuner
  reads and writes it, and a backup and restore has been tested.
- **Spare hardware before the main wheel.** Nothing is flashed to the owner's main wheel as
  a first test.

## The next release

| Track | Milestone | State |
|---|---|---|
| Companion | Read versions, health, controls, profile and setting changes; preview skins | Works on Windows (owner-tested) |
| Firmware | 1. Work out the stock update protocol from the Tuner, offline | [Sequence known](docs/protocol/firmware-update.md); checks on the wheel unknown |
| Firmware | 2. Find which board runs the menus and the panel buttons | Panel image found (EV-096); menu code open |
| Firmware | 3. Simulated updater with fault tests; no device access | Open |
| Firmware | 4. Prove recovery: stock image back onto spare hardware | Needs spare hardware |
| Firmware | 5. First small custom change, on spare hardware, then restore stock | Needs 1 to 4 and the owner's approval |
| Both | 6. The app installs the custom firmware and can put stock back | **Release** |

Later: game telemetry on a PC dash, presets, on-wheel skins and LEDs. Motor control stays
out until the hard safety gate and an independent review; a report recommending against it is
a valid outcome.

### Owner requests: button behavior

- **Choose which buttons drive the on-screen display**, for example a latch on SELECT that
  switches the D-pad between the wheel's screen and the game. The stock mapping has a latch
  option but doesn't cover SELECT, BACK, the D-pad or E2 (EV-083), so on the wheel this needs
  our own firmware. It is a target for the first custom firmware.
- **Power button: a long press powers off, a short press can be bound in games.** A short
  press sends nothing to the PC, holding K-Drive already turns the wheel off (EV-091), and the stock menu can't remap the button (EV-084, EV-085), so
  this needs our own firmware. It is a target for the first custom firmware. Until then T1, the covered switch, can serve as an
  ignition or engine-start button, because it already reaches the PC.

Until motor firmware is in scope, "better force feedback" means host-side presets within
the factory limits and game-side settings. Torque-limit overrides and protection changes
are out of scope at every stage ([safety](docs/safety.md)).

## Where we are

The companion reads the wheel on Windows. Firmware work is at milestone 1. See
[STATUS](docs/STATUS.md) for priorities.

The original PC/Xbox VelocityOne Race is the only target. Xbox and PS5 compatibility is
not promised, and console authentication is never bypassed.
