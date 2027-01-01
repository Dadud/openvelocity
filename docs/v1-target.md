# v1 target

Status: **approved by the owner** (2026-12-31). That covers building and simulating. Every flash still
needs its own yes.

**v1 in one sentence:** on a PC, the wheel runs our own open main program, set up from our
companion app, and anyone can put stock back.

## In v1

| Part | What v1 must do | Today |
|---|---|---|
| Main program | Steering, pedals, buttons and game force work like stock | Matches stock in simulation, side by side with stock's own program (EV-224) |
| Screen controls | By default, a long press on SELECT latches screen mode; let go, then D-pad to move, A to accept, B to go back. Every control can be changed | Works in simulation: long press, double press or a toggle, each with its own controls |
| Power button | **Exactly like stock by default.** Any extra use is something the player turns on, and holding it always switches off | Stock's timing works in simulation: 0.25 s to register, off after 3 s (EV-226; we had read it ten times too long). The owner's wheel does the same (EV-329) |
| Button binds | Short press and long press can do different things. A bind can be a game button, a spare button (for push-to-talk) or a PC media key (volume, mute) | Works in simulation: 16 binds |
| Companion app | Shows live controls; changes our firmware's settings | Live controls work. Every setting above can be changed, on a simulated wheel only |
| Install and return | One clear way to install ours and to put stock back | Built and rehearsed in simulation, from and to the real stock programs (EV-230), also with the connection for a real wheel (EV-331). Not yet run on one. [What it still needs](protocol/firmware-update.md#our-install-and-return-tool) |

**Changed by the owner on 2027-01-01:** every chip gets a program of ours, and nothing is installed before that
([decision 0014](decisions/0014-every-chip-ours.md), [state](every-chip.md)). The display keeps its maker's system.

Screen mode: while it is on, its controls go to the wheel's screen and not to the game. A button
still held when it ends reaches the game only after it is released and pressed again. It stays on
after SELECT is released. The same press again, or B on the first page, turns it off. The player
picks what turns it on: long press (default), double press, or a toggle switch. Each way can use
its own set of buttons. A short press on SELECT keeps its normal job. The screen shows when the
mode is on.

Bind rules: a push-to-talk bind acts the moment it is pressed and lasts until release, so that
button can't also have a long press. A button with both waits briefly to tell them apart. Binds are
stored on the wheel and work without the app running.

On the screen, a change works at once. A keeps it; B undoes it, or leaves when there is nothing to undo.

## Not in v1

- Our own motor firmware **on a wheel**, until the safety gate is met. It is written and simulated now.
- Xbox and PS5. Going back to stock brings Xbox back.
- F1-style rim, headphone jack, remaining panel lights, screen skins.
- Full macros: several steps, delays or repeats from one press. The bind format leaves room for them.
- A promised fix for the shut-offs. A force limit joins v1 only if a cause is found that the main
  program can address.

## Open questions

Everything still unknown about the first flash, and what would settle each, is in [first flash](first-flash.md).

| # | Question | How it gets answered | Who | Blocks |
|---|---|---|---|---|
| 1 | Can stock be put back after a failed flash? | Simulated: yes, if the loader stays in update mode after a power cut or question 3 is a yes ([results](protocol/firmware-update.md#when-an-update-goes-wrong)). No spare wheel, so neither can be tested safely first. Reading the missing loader part from the chip would answer both ([backup plan](backup-plan.md)) | Owner, with Claude | First flash |
| 2 | Can the chips be read out, or are they locked? | **On hold:** it needs a debug probe, which the owner chose not to get ([backup plan](backup-plan.md)). **Never unlock a locked chip:** that erases it, and part of its loader is in none of our files | Owner, with Claude | First flash |
| 3 | Is there a way into update mode when the main program won't start? | **Partly answered on the wheel (2026-12-31):** holding View while plugging in USB opens update mode, and a full power-off leaves it (EV-324). Also with our program, which had no USB (EV-349). Not shown with one that doesn't start | Owner, with Claude | First flash |
| 4 | Does the wheel accept a program that isn't Turtle Beach's? | **Yes** (2027-01-01): stock with one byte changed (EV-346) and ours (EV-347) | | Nothing |
| 5 | What does the stock power button do, exactly? | **Answered on the wheel (2027-01-01):** nothing on a tap, ENGINE (button 36) when held for a second, off after 3 to 4 s (EV-329). As in stock's code (EV-226), and ours does the same | | Nothing |
| 6 | Does our main program work with the stock panel, radio and rim? | **Stock panel: yes, in simulation** (EV-199, EV-229): buttons and game force work. On the wheel our 0.1.0 started, drew the dash and followed the rim, but had no USB, so buttons and pedals are still to be seen (EV-347) | Owner | First flash |
| 7 | How does the app recognise our firmware safely? | **Designed and built, in simulation** ([decision 0009](decisions/0009-recognising-our-firmware.md)). Decision 0003 is accepted; its [question about force strengths](decisions/0003-allowlisted-write-path.md#open-question) is open | Owner | App settings |
| 8 | Which USB ID do we ship with? | Put off by the owner until a release is near. Recommended: a free one from pid.codes ([options](decisions/0009-recognising-our-firmware.md#the-usb-number)) | Owner | Public release |
| 9 | Do media keys and extra buttons work without upsetting games? | Add them to the simulated wheel, then check on Windows after the first flash | Claude, then owner | Button binds |
| 10 | Can our program see where a toggle switch sits? | **Yes, from the stock code (EV-199).** The panel reports the position all the time; stock's main program shortens it to a 22 ms tap. Still to do: flick each switch on a wheel that runs ours | Owner | Nothing until then |
| 11 | Why does the wheel shut off? | Record at normal force with `tools/beamng/record.py`; note whether the power button brings it back | Owner | Nothing in v1 |

## Order of work

1. **Done in simulation:** questions 6 and 7, question 1, and the install and return tool.
   The power button, screen mode, button binds and their settings page are done in simulation.
2. **Done:** the two-minute power button check (EV-329).
3. Decided: no spare wheel ([decision 0010](decisions/0010-no-spare-wheel.md)). The read-only backup meant
   to replace it is on hold for lack of a debug probe ([backup plan](backup-plan.md)). Still to decide: whether to flash without one.
4. First flash: our main program, once the questions that block it are answered or the owner accepts them as
   open, with the owner's yes for that step. **Without a spare, a failed flash can cost the only wheel, even
   with a full backup** ([why](recovery.md#without-a-spare-wheel)).
5. Release when every row of the [release page](release.md) is done: every "In v1" row works on a real wheel and stock has been put back at least once.

Anything not on this page waits for a later release.
