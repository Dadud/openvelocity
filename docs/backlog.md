# Backlog

The only task list. Take the highest item that isn't blocked or claimed, and put your branch name next to it. Move
finished items to a checkpoint. **v1** marks what the approved [v1 target](v1-target.md) needs.

Order within a group is by how much it moves the release or teaches us.

## Can be done now, offline

| # | Item | Done when | Unlocks |
|---|---|---|---|
| B-01 | **Flash the stock firmware onto the virtual wheel and run it** (owner's acceptance test). Interrupts and the simulated update are there (`vwheel/core.py`, `vwheel/loader.py`). Waits for the owner's private files | Stock main and panel programs start from their images, talk to each other, and give the reports recorded on the real wheel. What can't be run is listed | Trust in every other simulated result |
| B-02 | In progress: eight combinations of guesses run (EV-207). Still open: rule some out with the stock programs, such as who clears the note. Work out what the missing 5.6 KB of the base loader may do, from what the stock programs and the known part expect of it | Each behavior that fits the evidence is a separate candidate, and update and recovery runs use all of them | v1 questions 1, 3, 4 |
| B-03 | **v1** How the app recognises our firmware, and our own USB ID | Design, then simulated round trip | App settings on a real wheel (with decision 0003) |
| B-04 | Run the stock motor program's force loop inside the virtual wheel, in place of the stand-in | Same scenarios with stock and stand-in, differences listed | A-31, A-35, A-36, A-38 |
| B-05 | What the stock motor chip does when the main chip goes silent (A-36, EV-203) | Read from the 1.9.2 check that EV-182 found | How long force can last if our program hangs |
| B-06 | A shorter watchdog in our firmware? Force can stay up to about 1.6 s, or 2.2 s with a slow clock, if our program hangs (EV-203) | Flash and USB timing leave room; rule in `openfw/RULES.md` | Safety on first flash |
| B-07 | Repeat the current force now and then. Stock's force message has no check sum, so noise can leave a wrong force in place (EV-204) | Noise scenario recovers within a set time | Force reliability |
| B-08 | Search the radio program for whatever sends the 55-byte frames (A-04), and re-read the Wi-Fi sender (U-05) | Sender found, or shown not to be there | Rim and pedals on a first flash |
| B-09 | Limit on how fast force may turn round (EV-190, EV-205). After v1 | Shown to help over the whole range of possible supplies, with its cost in feel | Shut-offs (U-01) |
| B-10 | F1-style rim, headphone jack, remaining panel lights. After v1 | Matches stock in simulation | |
| B-11 | Function-by-function database of the stock programs (name, role, evidence, confidence). Large | Each program's functions listed; no decompiled code in git | Motor design |
| B-12 | Own motor firmware, simulated only. After v1 | Runs on the plant model across its ranges; stock limits kept | |
| B-13 | Game telemetry and dash skins in the app. After v1 | | |

## Needs the owner or a wheel

| # | Item | What to do |
|---|---|---|
| O-01 | **v1** What the power button does | Two minutes with the companion open: a tap, a 3 s hold, a longer hold |
| O-02 | Label on the power adapter | A photo. It narrows the biggest unknown in the shut-off model (EV-205) |
| O-03 | **v1** Loader checks on a spare wheel: power cut in update mode, then Menu and View at power-on | See [update sequence](protocol/firmware-update.md#when-an-update-goes-wrong). Never on the main wheel first |
| O-04 | **v1** Decision 0003, settings writes | Accept, change or reject it, once B-03 is ready |
| O-05 | Passive recording of the stock Tuner | [Capture plan](protocol/capture-plan.md); needs one restart for USBPcap |
| O-06 | Shut-off recording | `python tools/beamng/record.py --steps 100`, at normal force |
| O-07 | Chip markings and debug pads | Only if a wheel gets opened anyway |

Dropped by the owner: a first flash that reads the wheel's memory out. Parked: Linux surveys, new devices, cosmetic work.
