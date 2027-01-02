# First install, step by step

**The [app](using-the-tools.md#the-app-with-our-firmware) now does steps 3 and 4 with two buttons** ([decision 0016](decisions/0016-test-release-and-the-app.md)). This page has the same with commands, what was done before, and what to check.

For the owner's wheel: VelocityOne Race for PC/Xbox, stock 1.92, Windows. **Nothing here is a go-ahead.** Every step marked **GO** needs
the owner's yes on that day. Why this order: [decision 0012](decisions/0012-first-install.md).

**It can cost the wheel.** There is no backup of any chip and no spare. What we don't know is in [first flash](first-flash.md).

## The build

`openvelocity-0.1.5.ovfw` is one file with everything we make ([what is in it](firmware-package.md)). This guide installs its `main.bin`, version 0.1.5, 17,412 bytes, SHA-256 `dd0e1bf413da05d2b7b99cfcb32b265c674424a8c6003f5df988d2cd3e041b4e`. Two builds with
`arm-none-eabi-gcc` 13.2.1 gave the same bytes. Any change to `openfw/` makes this line wrong: build, rehearse and update it again.
**0.1.5 hasn't been on the real wheel; 0.1.3 has, and Windows saw it (EV-378).** Since 0.1.4 it shows stock's USB number ([decision 0018](decisions/0018-the-stock-usb-number.md)), so keep the stock Tuner closed. 0.1.0 started there, but had no USB (EV-347, EV-348). In simulation 18 of 22 drives match stock within 2%. The other four
differ on purpose: force ends when the USB cable is out (EV-248), a square wave has the strength the game asked for (EV-351), and with no or loose hands a swing is damped (EV-352, EV-357),
also in a hard drift at full strength. One scenario fails on purpose: a bit flipped
by noise between the main and motor chips can change a force, because stock's message has no check sum.

## Before you start

| Check | Go | No-go |
|---|---|---|
| Power button and switching on, with stock | **Done on 2027-01-01**, as expected (EV-329, EV-330) | |
| `python -m openvelocity doctor` | Says base 1.92 | Any other version |
| Power | Laptop on mains, or a PC during calm weather. Adapter firmly in | A loose plug, a storm |
| Cable | The one that always worked, straight into the PC | A hub, a front port |
| PC | Sleep off, games and Steam closed | Windows wants to restart |
| Recorder | USBPcap installed, **the PC restarted once since**, PowerShell opened **as administrator** | `listen` in step 2 doesn't hear the wheel |
| The wheel | Rim on, hands off, nothing within its reach | |

Keep the stock Tuner installed. It is the vendor's way back. **Close it except where a step opens it:** in update mode it can
start an update without a click (EV-077).

## Step 1: stock over stock, with the Tuner (GO)

**Done on 2027-01-01, and a go** (EV-340). The vendor supports this. It showed that this wheel takes an update and comes back, and how it answers.
To do it again:

1. Restart the PC if USBPcap was installed since the last start. In PowerShell **as administrator**, in the repository's folder, run `& "C:\Program Files\USBPcap\USBPcapCMD.exe"` with no options. Note
   the number of the hub that has the wheel, then quit.
2. Start the recording with that number:

   ```powershell
   & "C:\Program Files\USBPcap\USBPcapCMD.exe" -d \\.\USBPcap1 -A --inject-descriptors -b 67108864 -o captures\update-stock.pcap
   ```

   The prompt comes back at once, because it records in the background. **The recording also holds what you type,** so enter no passwords.

3. Open the Tuner, keep it open and in front, go to **Firmware** and run **Part One** only (about 5 minutes). Skip Part Two, the screen. If the Tuner offers no update
   because 1.92 is current, stop here and tell Claude. **Don't unplug anything until the wheel is back.**
4. Close the Tuner. Stop the recording with `Stop-Process -Name USBPcapCMD`. Ctrl+C doesn't stop it, and the file can't be read until then.
5. Compare it. This only reads the file:

   ```powershell
   python -m openvelocity.update_recording captures\update-stock.pcap D:\Projects\velocityone-firmware\firmware\VelocityOneTuner_Firmware.bin
   ```

| Result | Then |
|---|---|
| Wheel works as before, `same as our plan` and `main chip: every message answered as our tool expects` are true | Go to step 2 |
| The wheel works, but one of the two is false | **No-go.** Our tool has to be changed first |
| The wheel doesn't come back | [If something goes wrong](#if-something-goes-wrong) |

Send Claude the printed text, never the recording.

## Steps 2 to 4: our tool (GO for each)

Only after step 1 was a go. Close the Tuner, also in the tray. In PowerShell, in the repository's folder, with our build in `generated`:

```powershell
$ours = "generated\openvelocity-0.1.5.ovfw"
$files = "D:\Projects\velocityone-firmware"
python -m openvelocity.real_link look $ours --archive $files
```

First see whether our tool hears the wheel, with the wheel on. This sends nothing and saves nothing:

```powershell
python -m openvelocity.real_link listen
```

Turn the rim and press a few buttons when it asks: left alone, the wheel sends only about one message every 3 seconds. It should say
`"hears the wheel": true` with many messages. If not, stop: **no-go**. The wheel's answers in update mode are a byte shorter
than Windows is told to expect, and Windows may hide them. So the tool takes them from the USB recorder, which caught every one in step 1
(EV-340, EV-341). `listen` can only prove this with the wheel in normal use, because update mode says nothing until something is written. The
first real test of it was step 2 on 2027-01-01, and it worked (EV-344).

`look` sends nothing either. It should say `"state": "running"`, `"program": "stock"` and `"version": "1.92"`, and no unfinished update.

Each step is then run twice: first as written here, which only says what it would do, and then with `--write` at the end. With `--write`
it shows a sentence, and nothing happens until it is typed. The app does the same with a button instead.

```powershell
python -m openvelocity.real_link stock $ours --archive $files    # step 2
python -m openvelocity.real_link marked $ours --archive $files   # step 2b
python -m openvelocity.real_link ours $ours --archive $files     # step 3
python -m openvelocity.real_link stock $ours --archive $files    # step 4
```

In update mode the rim flashes yellow. Stock then starts and centers itself without the button (EV-344). **Our program stays dark** (EV-347), with the
power light blinking briefly every 2.4 seconds: hold the power button for one second when the tool says so. It says `Done` when the wheel is back. Send Claude `generated\install\report.json`; it holds no serial numbers or folder names.

| Step | What is written | Go to the next if |
|---|---|---|
| 2 | Stock's main program, the same bytes as now. **Done on 2027-01-01** in one try (EV-344) | The wheel works as before: steering, pedals, paddles, buttons, a game |
| 2b | Stock with one figure changed: the dash should show **V9.92** (EV-345). The tool makes it from the owner's stock file each time; nobody has to build or copy anything | **Done on 2027-01-01**: V9.92 on the dash, all else as before (EV-346) |
| 3 | Our main program. **Tried once on 2027-01-01** with 0.1.0: it started, but Windows didn't see it (EV-347). 0.1.3 works (EV-378). Next is 0.1.5 | See the list below |
| 4 | Stock's main program again, whenever you like. **Done on 2027-01-01** over our 0.1.0, in one try (EV-349) | The wheel and the Tuner work as before |

**What step 2b tells us.** Whether the wheel starts a main program that isn't the maker's, byte for byte. One byte out of 156,184 differs. Back to stock: step 2's
command. If the dash still says V1.92, tell Claude. If the wheel stays in update mode (rim flashing yellow) or dark, its loader may refuse changed programs:
**run step 2's command, not step 2b again**, and then step 3 is off. If that doesn't help either, the table below.

**After step 3, hands off first.** Game force starts at 25%. Check in this order and stop at the first surprise:

1. The wheel centers itself once and then stands still. The dash shows `OPEN`, 25% and 900°. If it says `NO USB`, the chip's clock part doesn't run: go back to stock.
2. **Windows sees it:** `python -m openvelocity doctor` names OpenVelocity 0.1.5. If not within half a minute, stop here and go back to stock with View, below.
3. Holding the power button switches it off.
4. In the companion: steering, pedals, paddles, every button.
5. The menu: hold SELECT, D-pad, A, B. One dial click is one step.
6. One game at 25% force, **both hands on the rim**. Let go of it only when standing still: a swing with no hands is damped in simulation only (EV-352). Windows sees a new joystick, so games need their controls set again.
7. How it feels, still at 25%: kerbs and bumps should be clear, the middle should not rattle, and the force should never drop by itself
   while you hold the rim. The ten lights at the top show how hard the game pushes; red means the game asks for more than there is.
   Raise the strength in steps of 10, and stay at 50% or below for now: in simulation the guessed supply sags only near full strength.

## If something goes wrong

| What you see | Do |
|---|---|
| The wheel turns hard or doesn't stop | Pull the adapter. Don't hold the rim |
| The tool says it doesn't hear the wheel | Turn the rim while it waits. Our program says nothing while nothing moves |
| The tool stops and says it is still in update mode | Leave the wheel on. Run the same command again |
| The tool says the wheel never answered, or refused | Leave the wheel on. Open the Tuner: it puts stock back |
| Our program runs, but badly | Step 4. The Tuner can't do this by itself: it doesn't know our program. With View held as in the next row it can |
| The wheel doesn't start after an install, or Windows doesn't see it | Unplug the adapter **and** USB for 30 seconds. Hold **only View** (two squares, left; not Menu). Keep holding it, plug in the adapter, then USB, and hold it 5 more seconds. The rim flashes yellow. Then run step 4's command, or open the Tuner |
| The tool says it found the Xbox form of update mode | Menu was held, or both buttons. Unplug both for 30 seconds and do the row above again |
| View does nothing either | Unplug both and try once more. If it stays dead, stop: what is left is opening the wheel, and nobody has done that |
| The power went out during an install | Plug everything in again. In update mode, run the same command. If it stays dark, the row with View |

View has opened update mode on this wheel with stock (EV-324) and with our program that had no USB (EV-349). Nobody has tried it with a program that doesn't start.
