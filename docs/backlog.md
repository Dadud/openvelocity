# Backlog

The only task list. Take the highest item that isn't blocked or claimed, and put your branch name next to it. Move
finished items to a checkpoint. **v1** marks what the approved [v1 target](v1-target.md) needs.

Order within a group is by how much it moves the release or teaches us.

## Can be done now, offline

| # | Item | Done when | Unlocks |
|---|---|---|---|
| B-01 | **Flash the stock firmware onto the virtual wheel and run it** (owner's acceptance test). Interrupts and the simulated update are there (`vwheel/core.py`, `vwheel/loader.py`). Waits for the owner's private files | Stock main and panel programs start from their images, talk to each other, and give the reports recorded on the real wheel. What can't be run is listed | Trust in every other simulated result |
| B-02 | In progress: eight combinations of guesses run (EV-207). Still open: rule some out with the stock programs, such as who clears the note. Work out what the missing 5.6 KB of the base loader may do, from what the stock programs and the known part expect of it | Each behavior that fits the evidence is a separate candidate, and update and recovery runs use all of them | v1 questions 1, 3, 4 |
| B-04 | Run the stock motor program's force loop inside the virtual wheel, in place of the stand-in | Same scenarios with stock and stand-in, differences listed | A-31, A-35, A-36, A-38 |
| B-05 | What the stock motor chip does when the main chip goes silent (A-36, EV-203) | Read from the 1.9.2 check that EV-182 found | How long force can last if our program hangs |
| B-08 | Search the radio program for whatever sends the 55-byte frames (A-04), and re-read the Wi-Fi sender (U-05) | Sender found, or shown not to be there | Rim and pedals on a first flash |
| B-09 | Limit on how fast force may turn round (EV-190, EV-205). After v1 | Shown to help over the whole range of possible supplies, with its cost in feel | Shut-offs (U-01) |
| B-10 | F1-style rim, headphone jack, remaining panel lights. After v1 | Matches stock in simulation | |
| B-11 | Function-by-function database of the stock programs (name, role, evidence, confidence). Large | Each program's functions listed; no decompiled code in git | Motor design |
| B-12 | Own motor firmware, simulated only. After v1 | Runs on the plant model across its ranges; stock limits kept | |
| B-13 | Game telemetry and dash skins in the app. After v1 | | |
| B-14 | Compare the older official versions function by function, above all with 1.9.x. Only the motor settings, the force loop and two bugs are compared so far (EV-182, EV-186 to EV-188). Needs the private files | A table of what changed per version, and which changes can be shown by running them | Shut-offs (U-01) |
| B-15 | Virtual dashboard, the rest: `vwheel/drives.py` replays our pages with live pedals and shift dot. Still to do: speed, gear and other game telemetry, and stock's own pages | A drive with telemetry can be replayed and looked at without a wheel | Own dashboards (B-13) |
| B-16 | Decide what our main program does when the game freezes under load, or the position freezes or jumps (EV-218). First look at what stock does, after B-01 | Decision written, and the three drives show it | Safety of our force code |
| B-17 | Close what `tools/mutate.py` and `--coverage` show: planted bugs nobody notices, and parts of our programs no scenario reaches | Each survivor in force, recovery, settings, loader and physics is caught or explained | Trust in a PASS |
| B-18 | Let a recorded trace stand in for a chip, and swap stock, open, model and trace per chip. After B-01 | The five combinations in the owner's brief run from one command | Finding which part causes a difference |
| B-19 | Maps still missing: start-up and switch-off order, interrupts per stock program, everything kept in flash. Partly needs the private files | On the chip pages, with evidence | |
| B-20 | The rest of the updater: every row of the [fault table](protocol/firmware-update.md#every-way-it-can-go-wrong) through the install tool itself, and with the real stock file. Only a power cut halfway is played so far (EV-220) | Each fault ends in a picked-up update or clear advice | v1 |

## The owner's brief, phase by phase

| Phase | State | What is left |
|---|---|---|
| Reconciliation, 0 | Done | |
| 1 Firmware analysis | Main, motor, panel and pedals programs read; radio and rim only in outline | B-08, B-11, B-19 |
| 2 Older versions | Started | B-14 |
| 3 Hardware | [Architecture](architecture.md) and [matrix](hardware-matrix.md) from photos and firmware. Several chips unknown | O-02, O-07, U-06 |
| 4 Messages | USB, panel, motor and display links documented | B-08, O-05 |
| 5 Virtual wheel | Runs our programs. Stock not tried | B-01, B-04, B-18 |
| 6 Motor and physics | Model with ranges. Cogging, encoder and phase currents left out | O-02, O-06, B-12 |
| 7 Force scenarios | 22 drives with graphs and a comparison of two builds (EV-217) | B-16, and stock for comparison (B-01) | Decide what our main program does when the game freezes under load, or the position freezes or jumps (EV-218). First look at what stock does, after B-01 | Decision written, and the three drives show it | Safety of our force code |
| 8 Dashboard | Resources, pages and addresses documented; our own pages replayed in a drive | B-15 | Virtual dashboard, the rest: `vwheel/drives.py` replays our pages with live pedals and shift dot. Still to do: speed, gear and other game telemetry, and stock's own pages | A drive with telemetry can be replayed and looked at without a wheel | Own dashboards (B-13) |
| 9 Install research | Done as far as files allow | O-03 |
| 10 Updater | Install, return, inspect, settings backup, check and report on the virtual wheel (EV-220) | B-20 | The rest of the updater: every row of the [fault table](protocol/firmware-update.md#every-way-it-can-go-wrong) through the install tool itself, and with the real stock file. Only a power cut halfway is played so far (EV-220) | Each fault ends in a picked-up update or clear advice | v1 |
| 11 Failures | 16 faults for each loader guess (EV-215) | PS5 file on a PC wheel |
| 12 Back to stock | [Levels](recovery.md#how-far-restored-goes) defined, level 1 and 2 simulated | O-03 |
| 13 Test validation | Verdicts, seeds, reports, planted bugs, coverage | B-17 |
| 14 Hardware research | The table below | O-01 to O-07 |
| 15 Deliverables | Most pages exist | B-11, B-14, B-19 |

## Needs the owner or a wheel

| # | Item | What to do |
|---|---|---|
| O-01 | **v1** What the power button does | Two minutes with the companion open: a tap, a 3 s hold, a longer hold |
| O-02 | Label on the power adapter | A photo. It narrows the biggest unknown in the shut-off model (EV-205) |
| O-03 | **v1** Loader checks on a spare wheel: power cut in update mode, then Menu and View at power-on | See [update sequence](protocol/firmware-update.md#when-an-update-goes-wrong). Never on the main wheel first |
| O-04 | **v1** Force strengths from the app on a real wheel | Allow them, or keep them on the wheel's own screen ([decision 0003, open question](decisions/0003-allowlisted-write-path.md#open-question)). Ask with the first entry for our firmware |
| O-05 | Passive recording of the stock Tuner | [Capture plan](protocol/capture-plan.md); needs one restart for USBPcap |
| O-06 | Shut-off recording | `python tools/beamng/record.py --steps 100`, at normal force |
| O-07 | Chip markings and debug pads | Only if a wheel gets opened anyway |
| O-08 | **v1** Our USB number | The owner chose on 2026-12-31 to wait until a release is near. Ask again a couple of months before, because answers can take weeks. The [request is prepared](decisions/0009-recognising-our-firmware.md#the-usb-number) |

Dropped by the owner: a first flash that reads the wheel's memory out. Parked: Linux surveys, new devices, cosmetic work.
