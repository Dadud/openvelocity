# What the first public release still needs

The release is [v1](v1-target.md). Nothing is released until every row here is done.

**Decided by the owner on 2027-01-01:** no release until every chip runs our program ([decision 0014](decisions/0014-every-chip-ours.md)). That leaves two things in the way:

| What | State |
|---|---|
| The rim's loader | The rim has a USB socket (EV-380), so the way in is there. The Tuner sends it the same messages as the pedals (EV-381). Its loader is in no file we have, so a rehearsal has to start with the maker's own program over itself on the real rim |
| The motor's [safety gate](safety.md#path-out-of-these-prohibitions-roadmap-gates) | Can't be met at a desk. [What the review needs](motor-review.md) is written down, for whoever does it |

**Before that, a test release for the owner's wheel** ([decision 0016](decisions/0016-test-release-and-the-app.md)): the app, updates from the app, our main, panel, radio and pedals programs. Built with
`python tools/build_app.py generated/app` and `python tools/make_release.py FIRMWARE.ovfw generated/app OUT.zip`. Not for others: it shows the stock wheel's USB number ([decision 0018](decisions/0018-the-stock-usb-number.md)).

The rows below are needed as well, and are written for the main chip.

## Claude can do these

| # | What | State |
|---|---|---|
| R-1 | Main program does for the rim what stock's does: color and switch-off | Done in simulation, 0.1.3 (EV-374) |
| R-2 | A fixed build, the same bytes every time, rehearsed in simulation | 0.1.5 is the candidate ([install guide](install-guide.md#the-build)) |
| R-3 | An installer other people can use. The app now does it with two buttons. Still needed: Python, a USB recorder, and the stock file by hand | Works in the app. Rules for others proposed ([decision 0015](decisions/0015-installer-for-others.md)) |
| R-4 | It refuses every wheel that isn't the PC/Xbox Race with stock 1.92 or ours, and says why | Built (`installer.py`), seen on one wheel |
| R-5 | The companion changes settings on a real wheel that runs ours | Built ([decision 0016](decisions/0016-test-release-and-the-app.md)), not yet tried on the wheel (EV-377) |
| R-6 | A warning that can't be missed: it can ruin the wheel, and the maker's warranty may not cover it | In the app, above the button that starts it. The warranty isn't named yet |

## Only the owner can do these

| # | What | State |
|---|---|---|
| R-7 | One session at the wheel with the build: Windows sees it, then steering, pedals, buttons, menu, a game at 25%, then stock again ([steps](install-guide.md)) | 0.1.0 started there without USB (EV-347). Going back to stock worked (EV-349) |
| R-8 | A USB number of our own, asked for from the owner's GitHub account ([text](decisions/0009-recognising-our-firmware.md)). The number in the test build is stock's and may not be published | Text ready, license file ready |
| R-9 | Merge, tag and publish | Last |

## What stays unknown

- Whether a wheel whose program doesn't start at all still opens update mode ([first flash](first-flash.md), number 2). The release has to say so.
- Whether other wheels are the same inside. Ours has been on one.
