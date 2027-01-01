# Decision 0016: a test release for the owner's wheel, and an app that may change it

Date: 2027-01-01 · Status: **asked for by the owner** on 2027-01-01 ("Polish up the first release and let me test it. Full suite. Companion app, firmware update from the app, with our
firmware replacing as much as the code as we can"). Each install still needs the owner to start it and type the sentence.

## What changes

- **A test release goes to the owner only.** That lifts [decision 0014](0014-every-chip-ours.md)'s hold for installs of our **main program** on the owner's wheel. The
  public release still waits for every chip.
- **All six programs are in the firmware file.** The app can install one of them: the main program.
- **The motor program is in the file and locked.** The owner asked for it to be included. No tool can send it: the plan, the gate in `real_link.py` and the app each know the main
  chip only. It stays so until the [safety gate](../safety.md#path-out-of-these-prohibitions-roadmap-gates) is met.

Why not the panel, radio and pedals yet: our main program has not been seen on USB on a real wheel. With four new programs at once nobody could tell which one fails. Order after that: pedals
(their loader is in our files, and putting stock back is rehearsed with it), panel, radio. Each needs its own connection and rehearsal first.

## Updates from the app

This is [decision 0012](0012-first-install.md)'s tool, unchanged in what it may send, with a page in front.

| Rule | How it is kept |
|---|---|
| The app itself sends nothing | It opens a window with `real_link.py`. Only that file can write (`tests/test_no_write_paths.py`) |
| A web page, another program or a stray click can't start a write | Windows asks for permission, and a person has to type the sentence |
| Two goals only | Our main program, or stock |
| No start without the way back | The owner's stock file must match its SHA-256. It is never in the release |
| The app keeps its hands off | It doesn't look at the wheel or change settings while the window is open |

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
