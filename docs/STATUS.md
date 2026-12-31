# STATUS

The current state of the project in one page. Read this first, then
[`docs/code-map.md`](code-map.md) to find the code for your area.

This file is a snapshot, not a log. Change it only when the current state changes (a gate
moves, a blocker clears, the priorities change, or the verified counts below go up). The
history of each piece of work goes in its own file under [`docs/checkpoints/`](checkpoints/),
so parallel branches don't edit the same lines.

**Course correction 2026-12-30:** the primary objective is custom firmware plus a
companion app (decision 0005), and that firmware is our own, written from scratch
(decision 0006, [plan](open-firmware-plan.md)). The authoritative task queue is the table below — one
agent per task, do not duplicate. Checkpoints report: implemented / verified / unknown /
blocked / next task.

## Where things stand

| | |
|---|---|
| Release | No release until custom firmware **and** a companion app ship together ([decision 0005](decisions/0005-release-needs-firmware-and-app.md)) |
| Research phase | Phase 0 done; Phase 1 (passive protocol evidence) in progress |
| Gate 1 | Open. Owner-run passive Tuner trace ([capture runbook](protocol/capture-plan.md)) |
| Gate 2 | Open. Settings writes blocked until a live capture confirms transaction semantics |
| Hardware posture | Read-only. No device writes, flashing or motor tests ([safety](safety.md)) |
| Last verified | 401 tests pass; 37/37 archive entries match; evidence register up to EV-193 |
| Full history | [Checkpoint index](checkpoints/README.md) |

## Open blockers

- **No stock Tuner traffic captured yet.** USBPcap is installed but its driver needs the
  owner's one-time reboot; only an idle 24-frame read-only capture exists (EV-062).
  Blocks write-path acceptance (Gate 2), not simulator work.
- **Device-side authentication and image checks are unknown** (EV-104 supersedes EV-100:
  no standard hash constants in any shipped image, but non-standard checks remain
  possible). The pedals loader checks nothing, and the base loader is the same family, but
  the part that decides is missing from our files (EV-151, EV-152). Entering update
  mode erases part of the main program in console mode but not in PC mode (EV-164). What
  the loader does next is unknown, so it still can't be called harmless.
- **Owner-run only:** spare hardware for recovery tests; the passive Tuner capture.
- **Unknown:** bootloader entry at power-on, the installed rim version, panel kernel
  (factory DWIN kernel — no panel executable ships in the distribution).

## Next priorities

**The target is [v1](v1-target.md)**, approved by the owner on 2026-12-31. Motor work (T11) comes after it.

**Task queue (authoritative — one agent per task, do not duplicate):**

| # | Task | Agent | Deliverable | Acceptance | Dependencies |
|---|---|---|---|---|---|
| T1 | Offline updater simulator | hermes | `openvelocity.updater_sim` + fault tests | DONE (rebuilt with the corrected packets of EV-148/149; refuses motor and radio tags); bench test needs a spare wheel | Gate: owner hardware test |
| T2 | Menu and panel-button handling | hermes | Named functions + evidence rows for menu/display VP writes and panel inputs | DONE (EV-105 to EV-111, EV-116, EV-117); pin→name join recorded open | EV-095/096 |
| T3 | Companion app interface | hermes | `openvelocity companion` — local web app on existing modules | Landed: versions, live controls, setting changes, health, dash at `/dash.png`; owner usability check pending | USBPcap capture not needed |
| T4 | Passive Tuner capture | owner (+hermes tooling) | `captures/tuner-trace.pcapng` converted to JSONL | Handshake matches EV-076; converter runs | USBPcap reboot |
| T5 | Owner: spare hardware for recovery | owner | Bench wheel confirmed | Recovery proof possible (roadmap milestone 4); recovery research in docs/hardware-recovery.md (EV-112/113) | none |
| T6 | Settings-write allowlist entry (profile name) | hermes | `writer.py` + simulator tests (draft landed, e86dca1) | Simulator round trip green; hardware transport deferred to Gate-2 PR | Gate 2 for hardware use |
| T7 | Autonomous research completion (W1-W7) + live Tuner walk | hermes | `docs/research-plan.md` closure rows; Tuner live walk done (EV-135 to EV-137) | Open rows listed per closure row | live capture optional |
| T8 | SELECT latch patch | claude | `tools/firmware-patch/`, `fwpatch`, `thumb_sim` | DONE in simulation against the real stock code (EV-155); never run on hardware | T5 for any flash |
| T9 | Open panel firmware | claude | `openfw/panel` | DONE in simulation, reports match stock (EV-157); never run on hardware | T5 for any flash |
| T10 | Open main-chip firmware, controls | claude | `openfw/main`, PC only | DONE in simulation, controls match stock (EV-165); never run on hardware | T5 for any flash |
| T12 | Force feedback in the open main firmware | claude | `openfw/main`: USB force reports, end stops, relay to the motor chip | DONE in simulation: the stock motor program ends up with the same effects, end stops match (EV-167, EV-168); never run on hardware or a real computer | T5 for any flash |
| T13 | Menus and SELECT latch in the open main firmware | claude | `openfw/main`: display link, settings, bindable buttons | DONE in simulation (EV-170 to EV-174): seven settings, four profiles, eight bindable menu controls, saved on the wheel; never run on hardware | T5 for any flash |
| T14 | Companion app for the open firmware | claude | `openvelocity companion --simulate`: settings page for profiles, screen mode, button binds and the power button | DONE against a simulated wheel, also with the compiled firmware behind it; no link to a real wheel | Recognising our firmware; decision 0003; T5 |
| T15 | Screen mode, binds and stock power button in the open main firmware | claude | `openfw/main/controls.c`, settings format 2 | DONE in simulation (EV-192, EV-193); never run on hardware | T5 for any flash; owner's two-minute power button check |
| T11 | Motor model and effect comparison (stock force code runs in `motor_bench`; motor and supply not modelled yet) | claude-agent | simulated motor, effects compared with stock | Simulation only; safety gate before hardware | EV-158/159, EV-184 to EV-191 |

In order (goal: one release with both the open firmware and the companion app):

1. **P0** — simulate interrupted and damaged updates in full, with the missing loader part
   marked as a guess, then the install and return tool, simulated.
2. **P0** — run our main program against the stock panel program in simulation.
3. **P1** — let the companion recognise our firmware, and our own USB ID, before any link to a
   real wheel. Settings writes need the owner to accept decision 0003.
4. **After v1** — T11: motor model and a limit on how fast force can turn round (EV-190, EV-191);
   F1-style rim, headphone jack, the rest of the panel lights.
5. **Owner only** — a read-only backup of the chips or a spare wheel (T5), then a decision on
   each first flash.
6. Parked: finding the cause of the shut-offs under strong force. Resume with
   `python tools/beamng/record.py --steps 100` when the owner wants to.
7. Deferred: Linux ecosystem surveys, telemetry integrations, cosmetic repository work,
   release preparation, unrelated device support, research without an engineering
   question.

Deferred items stay recorded in `docs/related-work.md` and the changelog history.
