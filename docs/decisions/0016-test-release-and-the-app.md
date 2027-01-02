# Decision 0016: a test release for the owner's wheel, and an app that may change it

Date: 2027-01-01 · Status: **asked for by the owner** on 2027-01-01 ("Polish up the first release and let me test it. Full suite. Companion app, firmware update from the app, with our
firmware replacing as much as the code as we can"). Each install still needs the owner to start it and press the button under the warning. No agent does.

## What changes

- **A test release goes to the owner only.** That lifts [decision 0014](0014-every-chip-ours.md)'s hold for installs of our **main program** on the owner's wheel. The
  public release still waits for every chip.
- **All six programs are in the firmware file.** The app could install one of them at first: the main program.
- **The motor program is in the file and locked.** The owner asked for it to be included. No tool can send it: the plan, the gate in `real_link.py` and the app each know the main
  chip only. It stays so until the [safety gate](../safety.md#path-out-of-these-prohibitions-roadmap-gates) is met.

Why not the panel, radio and pedals yet: our main program has not been seen on USB on a real wheel. With four new programs at once nobody could tell which one fails. Order after that: pedals
(their loader is in our files, and putting stock back is rehearsed with it), panel, radio. Each needs its own connection and rehearsal first.

**Update, the same day:** the main program was seen on USB (EV-378), so the pedals joined.

## The pedals

| Rule | How it is kept |
|---|---|
| A connection of its own | `PedalsLink` finds only the pedals: `10F5:7079`, ours, and their update mode `10F5:7080`, release 0.03. The wheel's connection never finds them, and the other way round. This matters: **the wheel's update mode takes the same messages, for its main chip** |
| Two files only | Our pedals program and the owner's stock pedals file 1.04, both by SHA-256 (`installer.PEDALS_APPROVED`) |
| The same narrow path | The same gate, the same three tries, no "finish" after a gap, a note on disk, a confirmation of its own |
| A way back if nobody can reach our program | It is on trial until a computer has set it up once (EV-383) |
| Rehearsed first | With the maker's own loader out of the owner's file (EV-382) |
| The weak moment is told | Stock rewrites the pedals' loader at its first start (EV-369). Pedals unplugged then would stay dead. The app says so above the button |

## The control panel

| Rule | How it is kept |
|---|---|
| Only from stock | Refused unless the wheel runs stock. Until 2027-01-02 it was the other way round, but from our main program the real wheel refused the radio twice (EV-397) |
| The main program goes on again with it | Every update the wheel has seen ended with the main chip. What its loader does when only the panel is named, nobody knows |
| Same connection, wider gate only when asked | The gate takes the main chip, or the radio, the panel or both and then the main chip. The others only after they were chosen. The motor stays refused |
| Approved files only | `installer.PANEL_APPROVED`, the approved main program, and the owner's stock file |
| Named before it starts | The confirmation says which chips are erased |
| A person can see that it worked | Nothing the panel sends tells stock's program and ours apart, so ours lights the panel green for the first second (EV-385) |
| A panel that never answers can't hold the wheel back | "Install OpenVelocity" and "Put stock back" for the wheel write the main chip alone, also after an unfinished panel update. The stock Tuner writes every chip |

## The radio, and everything at once

Since 2027-01-01 the radio can be written too. The owner asked for it: "make it flash all the chips it can". "Install OpenVelocity" now puts ours on the radio, the panel and the main chip in one run,
in the order the stock Tuner uses. The rules are the panel's, and these:

| Rule | How it is kept |
|---|---|
| Our radio driver has never met a real chip (A-55) | The app says so before it starts. If it doesn't work, the rim, pedals and panel go quiet. The wheel's own USB doesn't need the radio, so stock can still be put back |
| Each chip can go back by itself | With stock on the main chip, the app can put stock on the radio, or on the radio and panel, and ours on the main chip. So a fault can be tracked down after one big install |
| The main chip alone stays possible | "Only on the main chip" |
| The motor stays out | The plan, the gate and `installer.CHIPS` have no way to name it |
| Approved files only | `installer.RADIO_APPROVED` |

One risk is open: that the loader can replace a radio program that doesn't work is inferred, not seen ([our radio program](../firmware/own-radio.md)).

The rim still has no connection.

## Updates from the app

Since [decision 0017](0017-a-windows-program.md) this is a Windows program. Since 2027-01-02 everything happens in its one window: the warning, a button, how far it is and how it
ended. The owner asked for it: "I don't like how I have to type in to agree to flash [...] Make it all included in the exe". The command line tool and the browser version still ask for
the sentence, because they can't tell a person's click from another program's.

This is [decision 0012](0012-first-install.md)'s tool, unchanged in what it may send, with a page in front. The app starts it for the wheel or for the pedals, never both.

| Rule | How it is kept |
|---|---|
| The app itself sends nothing | It starts a helper with `real_link.py`, as administrator and without a window. Only that file can write (`tests/test_no_write_paths.py`) |
| A web page or a stray click can't start a write | Two clicks, the second under the warning with Cancel preselected, and then Windows asks for permission |
| What was given up | Another program on the PC could start the helper itself. Windows would still ask, but our warning wouldn't be seen. It could only write the approved files |
| Two goals only | Our main program, or stock |
| No start without the way back | The owner's stock file must match its SHA-256. It is never in the release |
| The app keeps its hands off | It doesn't look at the wheel or change settings while an update runs, also after it was started again in the middle |

## Settings from the app

The first entry under [decision 0003](0003-allowlisted-write-path.md) for our own firmware.

| Rule | How it is kept |
|---|---|
| One message: our program's settings, report `4F`, 113 bytes | `WindowsBus.set_feature` refuses anything else |
| Only to a wheel that runs ours | Checked again before every write, by USB name and by its own ([0009](0009-recognising-our-firmware.md)). Stock never gets a message |
| Only values the firmware takes | Checked in the app and by the firmware |
| Read, change, read back | The app shows what the wheel really kept. A change made on the wheel in the meantime isn't overwritten without asking |
| **Strengths of force, spring and damping: 0 to 100%, as in the wheel's own menu** | Allowed by the owner on 2027-01-01 (decision card). They can't go above stock's limits, and force rises gradually |

Not done from 0003's list: a backup file before each write. The page has Export, and Undo brings back what was read.

## Evidence

In simulation the same connection changes the compiled firmware's settings, and they are there after a restart (EV-377). Nothing of it has met a real wheel.
