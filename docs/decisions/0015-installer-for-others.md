# Decision 0015: an installer that other people may use

Date: 2027-01-01 · Status: **proposed.** It permits nothing by itself. It needs the owner's yes, and a release, which waits for every chip ([release page](../release.md)).

## Context

[Decision 0012](0012-first-install.md) lets one person, the owner, write to one wheel. A public release puts the same tool in the hands of people who have never read these pages, with wheels nobody here
has seen. What the tool may send stays as it is. What changes is who runs it, and what they know.

## Proposed rules

| Rule | Why |
|---|---|
| Everything in 0012's table stays: main chip only, approved files only, dry run first, stops instead of guessing | It worked on the owner's wheel each time (EV-344, EV-346, EV-347, EV-349) |
| The way back comes first: the person brings their own copy of the stock file, and the tool starts only if its SHA-256 is the known one | We may not share the file, and without it our tool can't put stock back |
| Before the first write the person puts stock over stock | It shows that their wheel takes an update and that the tool hears its answers, with nothing of ours involved |
| Before that, they open update mode once with View and leave it again | The rescue has to be known before it is needed |
| Only the PC/Xbox Race, stock 1.92, loader 0.32. Any other version stops | Nothing else has been tried |
| One page before the button that starts it: it can ruin the wheel, there is no backup, no rescue has been tried on a wheel whose program doesn't start, and the warranty may be gone | They have to know what the owner knew |
| No USB recorder set up by hand, if it can be avoided | It needs an administrator and can record typed keys. Windows may hide the wheel's answers without it (EV-341), so this needs a test at the wheel |

## When it would be lifted

If one wheel doesn't come back and View doesn't help, the download is taken down until the cause is known.
