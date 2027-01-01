# Getting back to stock

**No repair of a wheel that doesn't start has been tried.** On the owner's wheel, stock went back on over our program, which ran but had no USB,
through View and our tool (EV-349). There will be no spare wheel
([decision 0010](decisions/0010-no-spare-wheel.md)), and the
[read-only backup](backup-plan.md) is on hold, so today a failed flash could only be repaired through update mode.

| Route | Rests on | Where |
|---|---|---|
| Reinstall with the stock Tuner while the wheel is in update mode | Done once on the wheel, over working stock (EV-340). Not tried after a failed update. The wheel must still reach update mode | [Update sequence](protocol/firmware-update.md) |
| Our own install and return tool | Worked on the owner's wheel, over stock and over our program (EV-344, EV-349) | [Same page](protocol/firmware-update.md#our-install-and-return-tool) |
| View held while plugging in USB opens update mode | Seen on the wheel with stock (EV-324) and with ours, without USB (EV-349). Hold only View: Menu opens an Xbox form our tool can't use. Not tried with a program that doesn't start | [Same page](protocol/firmware-update.md#into-and-out-of-update-mode-by-hand) |
| Programming a chip through its pads | A backup of that chip. Pads on the main board not found yet; the chips may be locked | [Hardware recovery](hardware-recovery.md), [backup plan](backup-plan.md) |

## Without a spare wheel

**A backup lowers the risk of a first flash. It does not remove it.** Even with a perfect copy of every chip:

- Putting a copy back means writing through the pads, which nobody has tried on this wheel. Trying it is itself a write.
- The first real test of any route above happens on the only wheel. If every route fails, the wheel is lost.
- A chip that turns out to be locked has no backup. If that is the main chip, the missing loader part stays a guess.

So the first flash still needs the owner's yes for that step, after seeing what the backup holds and what it lacks.

## How far "restored" goes

| Level | Means | State |
|---|---|---|
| 1. Starts | The stock programs run again | Simulated, if the loader keeps its note or a button combination works |
| 2. Same programs | Every program is byte for byte stock | Simulated for the main chip, the only one our tool writes |
| 3. Same data | Calibration, center, profiles, identity and console pairing are as before | **Unknown.** These aren't in update files. Our tool writes only the main program's slot; the loader note in the settings page changes |
| 4. Same as factory | A full read-out of every chip matches one taken before | **Not possible today.** No read-out exists; the [backup plan](backup-plan.md) is how we would get one |

Say which level you mean. Only a test on a wheel makes a level more than simulated.

## What stands in the way

1. The part of the base loader that decides what starts is in none of our files (A-20, EV-176).
2. We don't know whether the wheel checks what it is sent (A-22).
3. We don't know whether the chips can be read out. **Never unlock a locked chip:** it erases it.
4. An MD5 file next to a download shows the download is whole, not that the wheel would accept it.

What is still unanswered is listed in the [v1 target](v1-target.md#open-questions).
