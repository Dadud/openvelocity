# Backlog

The only task list. Take the highest item that isn't blocked or claimed, and put your branch name next to it. Move
finished items to a checkpoint. **v1** marks what the approved [v1 target](v1-target.md) needs.

**Until v1 is out, only v1 items are worked on** (owner, 2026-12-31). Everything else here is for after v1.

Order within a group is by how much it moves the release or teaches us.

## Can be done now, offline

| # | Item | Done when | Unlocks |
|---|---|---|---|
| B-02 | In progress: eight combinations of guesses run (EV-207). Still open: rule some out with the stock programs, which now run (EV-224), such as who clears the note. Work out what the missing 5.6 KB of the base loader may do, from what the stock programs and the known part expect of it | Each behavior that fits the evidence is a separate candidate, and update and recovery runs use all of them | v1 questions 1, 3, 4 |
| B-04 | The motor stand-in follows stock's own program (EV-241, EV-242). Left: the gentle end stop, dead bands, and the drives with stock's own motor program in them | The same drive with either gives the same force within 3% | A-38 |
| B-09 | Limit on how fast force may turn round (EV-190, EV-205). After v1 | Shown to help over the whole range of possible supplies, with its cost in feel | Shut-offs (U-01) |
| B-10 | F1-style rim, headphone jack, remaining panel lights. After v1 | Matches stock in simulation | |
| B-23 | Our own radio program: **done in simulation** ([page](firmware/own-radio.md)). Left: pairing another rim, in ours and in [our rim program](firmware/own-rim.md) (B-24, otherwise done in simulation) | Pairing works with stock's rim program and with ours, in simulation | Every chip ours |
| B-27 | **Next.** What the [release page](release.md) lists for Claude: an installer for other people. Updates and settings from the app are built (decision 0016). The pedals program can be installed from the app too (EV-382) and waits for the owner. Next: the rim, as far as it goes without its loader (EV-381). The panel and the radio can be installed from the app (EV-385, EV-391). The real wheel refused the radio twice from ours, so it now starts from stock (EV-397) and waits for the owner | Every row there is done or waits for the owner | v1 |
| B-12 | Our own motor program, simulated only: **written and compared with stock** ([page](firmware/own-motor.md)). Left: the plant model's whole range, recorded drives, a cheap check for a frozen sensor | Runs on the plant model across its ranges; stock limits kept; the drives compared with stock's program | Every chip ours |
| B-13 | Game telemetry and dash skins in the app. After v1 | | |
| B-14 | After v1. Compare the older PC versions function by function, above all 1.7.8 and 1.9.x. PC 1.92 against PS5 0.14 is [done](firmware/variants.md), and `functions.py compare` does the matching. Needs the older update files | A table of what changed per version, and which changes can be shown by running them | Shut-offs (U-01) |
| B-21 | After v1. Run the motor program's supply monitor (EV-258) in `motor_bench` or the virtual wheel, and find out whether the loader starts the watchdog | Shown what the force does while the chip restarts after a supply sag, and how long that takes | Shut-offs (U-01) |
| B-15 | Virtual dashboard, the rest: `vwheel/drives.py` replays our pages with live pedals and shift dot. Still to do: speed, gear and other game telemetry, and stock's own pages | A drive with telemetry can be replayed and looked at without a wheel | Own dashboards (B-13) |
| B-17 | Close what `tools/mutate.py` and `--coverage` show: planted bugs nobody notices, and parts of our programs no scenario reaches | Each survivor in force, recovery, settings, loader and physics is caught or explained | Trust in a PASS |
| B-18 | Let a recorded trace stand in for a chip, and swap stock, open, model and trace per chip. | The five combinations in the owner's brief run from one command | Finding which part causes a difference |
| B-22 | Put our look on the wheel's screen (EV-355). Asked for by the owner on 2027-01-01 | Built and in the app ([decision 0013](decisions/0013-screen-write.md), EV-398). Waits for the owner to press the two buttons and look at the screen | Own look on the wheel |

## The owner's brief, phase by phase

| Phase | State | What is left |
|---|---|---|
| Reconciliation, 0 | Done | |
| 1 Firmware analysis | All programs read in outline, [every function listed](firmware/functions/README.md). The radio maker's library is not read | |
| 2 Older versions | PC 1.92 and PS5 0.14 compared. One public release note found (EV-228). Base files are in the vendor's public folder (EV-320) | B-14 |
| 3 Hardware | [Architecture](architecture.md) and [matrix](hardware-matrix.md) from photos and firmware. Several chips unknown | O-07, U-06 |
| 4 Messages | USB, panel, motor, radio, rim and display links documented | O-05 |
| 5 Virtual wheel | Runs our programs and stock's main, panel, motor and radio programs (EV-224, EV-234, EV-240) | B-04, B-18 |
| 6 Motor and physics | Model with ranges. Cogging, encoder and phase currents left out | O-06, B-12 |
| 7 Force scenarios | 22 drives with graphs and a comparison of two builds (EV-217), and with stock (EV-233) | B-18 |
| 8 Dashboard | Resources, pages and addresses documented; our own pages replayed in a drive | B-15 |
| 9 Install research | Done as far as files allow | O-03 |
| 10 Updater | Install, return, inspect, settings backup, check and report on the virtual wheel, from and to the real stock file (EV-230) and with a silent loader (EV-231) | |
| 11 Failures | 16 faults for each loader guess (EV-215) | PS5 file on a PC wheel |
| 12 Back to stock | [Levels](recovery.md#how-far-restored-goes) defined, level 1 and 2 simulated | O-03 |
| 13 Test validation | Verdicts, seeds, reports, planted bugs, coverage | B-17 |
| 14 Hardware research | The table below | O-01 to O-07 |
| 15 Deliverables | Most pages exist | B-14 |

## Needs the owner or a wheel

| # | Item | What to do |
|---|---|---|
| O-01 | ~~**v1** What the power button does~~ | Done on 2027-01-01, as stock's code says (EV-329). Still open, not for v1: how long it has to be held to switch on (EV-232) |
| O-03 | ~~Loader checks on a spare wheel~~ | Replaced by O-09: there will be no spare wheel. Seen on the owner's wheel: View held while plugging in USB opens update mode, and a full power-off leaves it (EV-324). Still unknown: what the wheel does after an update is cut off |
| O-04 | **v1** Force strengths from the app on a real wheel | Allow them, or keep them on the wheel's own screen ([decision 0003, open question](decisions/0003-allowlisted-write-path.md#open-question)). Ask with the first entry for our firmware |
| O-05 | Passive recording of the stock Tuner | [Capture plan](protocol/capture-plan.md); needs one restart for USBPcap |
| O-06 | Shut-off recording | `python tools/beamng/record.py --steps 100`, at normal force |
| O-07 | Chip markings and debug pads | Part of O-09 |
| O-09 | **v1** Read-only backup of the wheel. Replaces O-03, since there will be no spare wheel ([decision 0010](decisions/0010-no-spare-wheel.md)) | On hold: the owner chose not to get a debug probe. See the [backup plan](backup-plan.md) |
| O-08 | **v1** Our USB number | The owner chose on 2026-12-31 to wait until a release is near. Ask again a couple of months before, because answers can take weeks. The [request is prepared](decisions/0009-recognising-our-firmware.md#the-usb-number) |

Dropped by the owner: a first flash that reads the wheel's memory out. Parked: Linux surveys, new devices, cosmetic work.
