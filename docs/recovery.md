# Getting back to stock

**Nothing here has been tried on a wheel.** Until a route is shown to work on spare hardware, no
program of ours may be installed on that kind of hardware.

| Route | Rests on | Where |
|---|---|---|
| Reinstall with the stock Tuner while the wheel is in update mode | The vendor offers a reinstall. The wheel must still reach update mode | [Update sequence](protocol/firmware-update.md) |
| Our own install and return tool | Works on a simulated wheel only | [Same page](protocol/firmware-update.md#our-install-and-return-tool) |
| Menu and View at power-on | A guess about the missing loader part (EV-200) | [Same page](protocol/firmware-update.md#when-an-update-goes-wrong) |
| Programming a chip through its pads | Pads on the main board not found yet; the chips may be locked | [Hardware recovery](hardware-recovery.md) |

## How far "restored" goes

| Level | Means | State |
|---|---|---|
| 1. Starts | The stock programs run again | Simulated, if the loader keeps its note or a button combination works |
| 2. Same programs | Every program is byte for byte stock | Simulated for the main chip, the only one our tool writes |
| 3. Same data | Calibration, center, profiles, identity and console pairing are as before | **Unknown.** These aren't in update files. Our tool writes only the main program's slot; the loader note in the settings page changes |
| 4. Same as factory | A full read-out of every chip matches one taken before | **Not possible today.** No read-out exists |

Say which level you mean. Only a test on a wheel makes a level more than simulated.

## What stands in the way

1. The part of the base loader that decides what starts is in none of our files (A-20, EV-176).
2. We don't know whether the wheel checks what it is sent (A-22).
3. We don't know whether the chips can be read out. **Never unlock a locked chip:** it erases it.
4. An MD5 file next to a download shows the download is whole, not that the wheel would accept it.

The checks for a spare wheel are listed in the [v1 target](v1-target.md#open-questions).
