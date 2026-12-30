# Roadmap

OpenVelocity's long-term goal is an open companion app and, step by step, open firmware for
the original PC/Xbox VelocityOne Race. That covers easy presets, better force-feedback
tuning, custom dash skins, automatic game support, rim LED and RPM-gauge colors, clearer
on-device settings navigation, and eventually flashing the wheel from our own app.

We get there in small releases. Each one is useful by itself, and each step that touches
the wheel waits for the evidence and recovery gates in the
[detailed roadmap](docs/VelocityOne_Race_Roadmap.md#4-roadmap-with-completion-gates).
[Decision 0002](docs/decisions/0002-staged-releases.md) records why the releases are cut
this way.

## Principles

- **Simple first.** The first real release only reads from the wheel. Features grow from there.
- **Host side before device side.** Do on the PC whatever can be done there.
- **Stock firmware before custom firmware.** Most of the vision can ship on stock firmware.
- **Read before write.** No setting is written until a capture shows how the stock Tuner
  reads and writes it, and a backup and restore has been tested.
- **Spare hardware before the main wheel.** Nothing is flashed to the owner's main wheel as
  a first test.

## Releases

| Release | What you get | What it waits on | Done when |
|---|---|---|---|
| v0.0.1 — Developer preview | Archive checks, offline image inspection, synthetic replay, evidence register | — | Shipped |
| **v0.1 — Read-only companion** (first real release) | `devices`, `info` and `doctor`; a live monitor for steering, pedals and buttons (raw and scaled); offline dash skin preview to an image; Windows and Linux | An owner-run, read-only session mapping each physical control to its input field. **No Tuner capture needed.** | Owner has run it read-only on a real wheel on Windows; Linux passes automated tests and is labeled untested on a real wheel, because the owner has no Linux PC; CI covers Python 3.10 to 3.14; install docs; still no write path |
| v0.2 — Game telemetry on the PC | Game telemetry readers behind one schema (speed, RPM, max RPM, gear, lap, delta, fuel, flags), BeamNG first; a PC dash window using the same skins; shift-light and RPM color profiles defined for later on-wheel use | Nothing from the wheel. One game per issue | Schema documented with explicit "unavailable" fields; recorded telemetry fixtures replay in tests |
| v0.3 — Settings and presets | Read current wheel settings and save them as a preset; compare presets; restore a small allowlist of non-motor settings; switch presets by detected game | Owner's passive Tuner capture ([capture plan](docs/protocol/capture-plan.md)), typed parser (Gate 1), an accepted write path design, a simulated device, owner-tested backup and restore | Gate 2 |
| v0.4 — Skins and LEDs on the wheel | Live telemetry on the dash and rim LEDs, if the stock protocol accepts host-sent data; custom dash skins through the stock display update path (the Tuner sends display resources over HID, EV-050); RPM gauge coloring | A capture of how the stock Tuner and games feed the dash and LEDs; stock display recovery shown on a spare display or rim | Gate 3 |
| v0.5 — Our own updater, stock images | Flash the archived stock images from OpenVelocity: strict image allowlist, dry run, explicit confirmation | Updater state machine from evidence, fault-injection tests, recovery demonstrated on spare hardware | Gate 4 |
| v1.x — Our own firmware, one part at a time | Rim (buttons, LEDs), shifter, pedals, then display menus and on-device settings navigation, then base communication firmware | Per-component Gate 5 | Gate 5 per component |
| Later, maybe never — Motor control | Custom force-feedback firmware | Phase 6 hard safety gate and an independent safety review | Gate 6. A report recommending against it is a valid outcome |

### Owner requests: button behavior

- **Choose which buttons drive the on-screen display**, for example a latch on SELECT that
  switches the D-pad between the wheel's screen and the game. The stock mapping has a latch
  option but doesn't cover SELECT, BACK, the D-pad or E2 (EV-083), so on the wheel this needs
  our own firmware (v1.x). A PC dash window (v0.2) can offer it for its own pages earlier.
- **Power button: a long press powers off, a short press can be bound in games.** A short
  press sends nothing to the PC, holding K-Drive already turns the wheel off (EV-091), and the stock menu can't remap the button (EV-084, EV-085), so
  this needs our own firmware (v1.x). Until then T1, the covered switch, can serve as an
  ignition or engine-start button, because it already reaches the PC.

Until motor firmware is in scope, "better force feedback" means host-side presets within
the factory limits and game-side settings. Torque-limit overrides and protection changes
are out of scope at every stage ([safety](docs/safety.md)).

## Tracks that can move in parallel

| Track | Code-map areas | Feeds releases | Needs the wheel or the private archive? |
|---|---|---|---|
| Live input and device info | `protocol`, `cli` | v0.1 | Final field mapping is owner-run; parser and tests are not |
| Dash skins and preview | `display` | v0.1, v0.4 | Preview and authoring: no. Comparing with stock resources: archive |
| Game telemetry | `telemetry`, `cli` | v0.2, v0.4 | No |
| Captures and protocol | `protocol` | v0.3, v0.4 | Capture is owner-run; converter, schema and parsers are not |
| Write path and simulator | `protocol` | v0.3 onward | No |
| Native and Tuner analysis | `native`, `tuner` | v0.3 onward | Archive |
| Updater and recovery | `protocol` | v0.5 onward | Recovery tests need spare hardware |

## Where we are

v0.0.1 is out. Research Phase 1 (passive protocol evidence) is in progress and work is
moving toward v0.1. See [STATUS](docs/STATUS.md) for the current checkpoint and priorities.

The original PC/Xbox VelocityOne Race is the only target. Xbox and PS5 compatibility is
not promised, and console authentication is never bypassed.
