# Decision 0018: our test build shows the stock wheel's USB number

Date: 2027-01-01 · Status: **chosen by the owner** on 2027-01-01 ("i just want beamng to reconize it as a turtle beach and apply the default map that should be usable", then a tap on
"Yes, use Turtle Beach's USB number"). For the owner's own wheel only.

## What changes

- From 0.1.4 our main program says `10F5:7077`, the number of stock's wheel, instead of the test number `1209:0001`. Games pick their default setup by that number (EV-386).
- The names stay ours: "OpenVelocity" and "OpenVelocity wheel (test build)". Nobody is told that this is the maker's program.
- The app no longer writes anything into BeamNG. The button for it lasted one test version.

## How we still tell ours and stock apart

Nothing of ours may go to a stock wheel ([0009](0009-recognising-our-firmware.md)), so the number alone must never decide.

| Sign | Stock 1.92 | Ours |
|---|---|---|
| Release in the USB description | 1.92 | below 1.00 |
| Length of the longest feature report | not 113 | 113 |
| Our own identity report | never asked for | asked for only when both signs above say ours, and must be right |

Our 0.1.3 with the old number is still recognised, so it can be updated.

## What it costs

- **The stock Tuner can take our program for stock.** Nobody knows what it would send. It stays closed while ours is installed.
- **A public release can't ship like this.** The number belongs to Turtle Beach. That needs a decision of its own; the free number in 0009 is still the plan for it.
