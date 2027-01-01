# Roadmap

## The mission

Understand the original PC/Xbox VelocityOne Race well enough to give it open firmware and an open
companion app, without ever risking the way back to stock.

1. Understand the hardware.
2. Understand the stock firmware.
3. Write down its behavior and messages completely.
4. Simulate the whole wheel faithfully, with evidence for each part.
5. Write our own replacement firmware from scratch.
6. Build a modern companion app that can grow.
7. Improve features, reliability and force quality.
8. Install safely and reversibly.
9. Restore stock completely, where that can be shown to work.
10. Keep it all maintainable and repeatable.

Only the PC/Xbox model is a target. Our firmware works on PCs; consoles need authentication we never bypass.

## The next release: v1

**The next public release has both a companion app and our own firmware** ([decision 0005](docs/decisions/0005-release-needs-firmware-and-app.md)).
What it contains is the approved [v1 target](docs/v1-target.md). Until then there are no releases.

| Milestone | State |
|---|---|
| 1. Stock update sequence known | Done offline (EV-148, EV-149). The wheel's side is partly unknown |
| 2. Menus and panel buttons understood | Done offline |
| 3. A program of ours for [every chip](docs/every-chip.md) | All six are written and run together in simulation. The motor's stays there until its [safety gate](docs/safety.md) is met |
| 4. Updates that go wrong, simulated | Done for each guess about the loader (EV-195, EV-198) |
| 5. **Stock firmware runs on the virtual wheel** | Done for all four programs in the base (EV-224, EV-225, EV-234, EV-240) and the rim's (EV-244). [Where it may differ from the real wheel](docs/simulation/fidelity.md) |
| 6. The app recognises our firmware and changes its settings | Done on a simulated wheel (EV-208). A real one needs an approved entry under decision 0003 |
| 7. Read-only backup of the wheel, as far as its chips allow | On hold: the owner chose not to get a debug probe ([plan](docs/backup-plan.md)) |
| 8. First flash of our main program, then stock again | Tried on 2027-01-01 with an early build: it started, without USB, and stock went back on (EV-347, EV-349). No new install until every chip has a program of ours ([decision 0014](docs/decisions/0014-every-chip-ours.md)) |
| 9. The app installs ours and puts stock back | **Release** |

## After v1

A motor model good enough to judge force changes, a limit on how fast force can turn round, telemetry on a
dash, skins and lights, the F1-style rim. Our own motor firmware stays in simulation until the hard gate in
[safety](docs/safety.md) is met; deciding against it is a valid outcome.

## Principles

- **Firmware and app together.** Work that moves neither waits.
- **Read before write.** No setting is written to a real wheel until reading, backup and restore are proven.
- **A read-only backup before any flash.** There will be no spare wheel ([decision 0010](docs/decisions/0010-no-spare-wheel.md)).
- **No higher torque limits and no disabled protections**, at any stage.

Tasks are in the [backlog](docs/backlog.md), the current state in [STATUS](docs/STATUS.md).
