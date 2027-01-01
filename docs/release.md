# What the first public release still needs

The release is [v1](v1-target.md). Nothing is released until every row here is done.

**Waiting for the owner:** whether v1 needs a program of ours on every chip ([decision 0014](decisions/0014-every-chip-ours.md)) or only on the main chip, with stock's on the others.
With every chip, it also waits for a way into the rim (EV-366) and the motor's [safety gate](safety.md#path-out-of-these-prohibitions-roadmap-gates), and neither can be met at a desk. The rows below are for the main chip.

## Claude can do these

| # | What | State |
|---|---|---|
| R-1 | Main program does for the rim what stock's does: color and switch-off | Done in simulation, 0.1.3 (EV-374) |
| R-2 | A fixed build, the same bytes every time, rehearsed in simulation | 0.1.3 is the candidate ([install guide](install-guide.md#the-build)) |
| R-3 | An installer other people can use. Today it takes Python, a USB recorder run as administrator, the stock file by hand, and steps written for the owner's computer | Rules proposed ([decision 0015](decisions/0015-installer-for-others.md)) |
| R-4 | It refuses every wheel that isn't the PC/Xbox Race with stock 1.92 or ours, and says why | Built (`installer.py`), seen on one wheel |
| R-5 | The companion changes settings on a real wheel that runs ours | Simulated only. Needs a connection of its own under [decision 0003](decisions/0003-allowlisted-write-path.md), and its [open question](decisions/0003-allowlisted-write-path.md#open-question) answered |
| R-6 | A warning that can't be missed: it can ruin the wheel, and the maker's warranty may not cover it | Open |

## Only the owner can do these

| # | What | State |
|---|---|---|
| R-7 | One session at the wheel with the build: Windows sees it, then steering, pedals, buttons, menu, a game at 25%, then stock again ([steps](install-guide.md)) | 0.1.0 started there without USB (EV-347). Going back to stock worked (EV-349) |
| R-8 | A USB number of our own, asked for from the owner's GitHub account ([text](decisions/0009-recognising-our-firmware.md)). The test number in the build may not be published | Text ready, license file ready |
| R-9 | Merge, tag and publish | Last |

## What stays unknown

- Whether a wheel whose program doesn't start at all still opens update mode ([first flash](first-flash.md), number 2). The release has to say so.
- Whether other wheels are the same inside. Ours has been on one.
