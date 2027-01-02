# How the stock Tuner updates the wheel (static analysis)

Read from the Tuner's code and the firmware images. **OpenVelocity sends none of this.**
**The sequence has been recorded once on the wheel** (EV-340); the rest has not been tested. "Inferred" marks what we concluded from a
related image instead of reading it in the base's own code.

## The sequence

1. Download the shifter and base images, and send the shifter image.
2. Send `67 64`. The main program leaves a note for the loader and restarts. In PC mode it
   erases nothing; in console mode it first **erases the end of itself** (EV-164, corrects EV-150).
3. Wait up to a minute for USB product 7078 (7093 on PS5).
4. For each part, in the order radio, motor, panel, main:
   - erase: `01 <tag+1> 00`, then wait 3.5 seconds;
   - blocks: 64 bytes, `01 <tag> 38 <block number LE16> <56 data bytes>`, padded with `ff`.
5. Finish once, after the last part: `01 83 00`. The wheel restarts.

Recorded on the owner's wheel on 2027-01-01, stock 1.92 over 1.92: the same 7,623 messages in the same order (EV-340). On the
cable each is 63 bytes, and the wheel answers every one with 8 bytes, `01 99 00` and filling. **After each erase a second answer
follows, `01 99 07`, most likely "erase finished"** (EV-341). It came 1.9 s after the erase for radio, motor and panel, and 3.39 s
after it for main. The Tuner's next block came at 3.52 s, so wait for this answer instead of a fixed time.

(EV-148, EV-149. This replaces the byte patterns in EV-110, which had one shared packet for
erase and finish, and a wrapped byte offset in place of the block number.)

| Part | Base file range | Tag | What it is | Basis |
|---|---|---|---|---|
| 1 | `0x00000`–`0x2c000` | `0xc0` | Bluetooth radio (RISC-V CH58x) | EV-008; very likely the link to the rim (EV-098) |
| 2 | `0x2c000`–`0x39000` | `0xa0` | **Motor controller. Never flashed; design only** | Inferred (EV-095, EV-158) |
| 3 | `0x39000`–`0x42000` | `0xb0` | Control panel: buttons, toggles, dials, probably lights | Inferred (EV-096) |
| 4 | `0x48000`–end | `0x80` | USB and main program | EV-064 |

Bytes `0x42000`–`0x48000` hold a pedals-family image that this sequence never sends (EV-097).
The loader also knows a fifth tag, `0xd0`, that the Tuner never uses (EV-148).
The rim, pedals and display have their own update paths.

## What this means for custom firmware

- **Parts are erased and written separately.** An update that never names the motor
  controller works: ours have never named it (EV-346, EV-378). Our update model refuses its tags in two places.
- **Plan to rewrite the main program every time**, even for a panel-only change. Console mode
  damages it in step 2. PC mode doesn't, but nobody has seen what the loader does next, so
  don't count on a harmless trip into update mode.
- **The loader probably checks nothing.** The complete loader in the pedals image has no
  checksum or signature, and starts any program whose first word isn't blank (EV-152). The
  base loader is the same family, but the part of it that decides is missing from our files.
- **A lost block goes unnoticed** unless the sender waits for replies. The Tuner doesn't. Our
  model stops before "finish" when a reply is missing. The base loader
  answered every message of a healthy update (EV-340).

## The loader

An old copy of most of the base loader sits unused after the main program in the shipped
files: `0x080015f8`–`0x08009f44` in the PS5 file, a shorter piece in the PC file (EV-151).
The first 5.6 KB is missing. It holds the packet handler and the decision to stay in the
loader or start the program (EV-176).

**Where to look for the rest:** the main program is laid over this copy, so older files can show
more. We checked seven, back to 1.4.6 and PS5 0.11 (EV-178). The best adds 64 bytes, the end of the
loader's start-up routine (EV-179). A file older than 1.4.6 might show more; otherwise the rest has
to be read from a chip.

- The pedals loader stays put until an update finishes, so an interrupted update can be
  repeated. The base loader probably does the same (inferred).
- **By hand:** hold View while plugging in USB ([below](#into-and-out-of-update-mode-by-hand)). The loader sets up Menu and View in
  the same routine that loads the "stay in update mode" note (EV-200). The code that looks at them is in the missing part.
- We found no combination in stock's running main program. From there, the only way in that we found is the USB command.
- **Not update mode:** holding SELECT on one settings screen erases the saved profiles and restarts.

That the note lasts until an update finishes is still unconfirmed. See [recovery](../hardware-recovery.md).

### Into and out of update mode by hand

Done once on the owner's wheel on 2026-12-31, with the Tuner closed and nothing sent to it (EV-324):

1. Switch the wheel off and unplug USB from the base.
2. Hold **View** and plug USB in. The wheel shows up as `10F5:7078`, version 0.32. The vendor says the rim lights blink yellow;
   the rim was off, so that wasn't seen. Base lights and screen showed nothing.
3. To leave: unplug **both** the adapter and USB, wait, and plug them in again with nothing held. Before that full power-off it
   stayed in update mode.

**Keep the Tuner closed.** The vendor says the update starts by itself once it is open (EV-325), which agrees with EV-077.

This says nothing about the note: entering by button may not write one. So whether an update that was cut off comes back in update
mode is still a guess (A-21).

**Not the same thing:** Share and Menu held, then the Xbox button, opens a recovery mode for the screen only. All lights blink red
and USB still shows `10F5:7077` (EV-326).

## When an update goes wrong

Simulated with `python -m openvelocity.updater_sim OUR_MAIN.bin` (EV-194, EV-195). Because entering update
mode is itself a note and a restart, the loader must obey that note at least once. What we don't know
is whether it lasts.

| If the loader... | Power cut while installing ours | Power cut while putting stock back |
|---|---|---|
| keeps the note until the update finishes (as the pedals loader does) | Always back in update mode | Always back in update mode |
| forgets it, but holding View works | 5% of moments need the buttons, the rest recover alone | Nearly always needs the buttons |
| forgets it, and holding View does nothing | **5% need the wheel opened** | **Nearly always needs the wheel opened** |

- **Our program checks itself** at every start and asks for the loader if a block is missing. Stock doesn't,
  which is why putting stock back is the riskier direction.
- **Blocks go in the stock Tuner's order.** Sending the first block last would close almost the whole
  gap, but ruins every update if the loader ignores block numbers. `first_block_last` stays off until
  a spare wheel shows that numbers count.
- **Never send "finish" after a missing reply.** Without it the wheel stays in update mode.
- A half-written panel can be sent again, because the main program still runs.

**The same on the whole virtual wheel** (`python -m openvelocity.vwheel generated/openfw update update-cut`,
EV-207). There the packets cross the simulated USB cable, a stand-in loader (`vwheel/loader.py`) writes
flash at the chip's speed, and our real compiled program decides what happens after the cut:

| Guess about the missing code | Why it is possible | Four power cuts while installing ours |
|---|---|---|
| Note kept until "finish" | the pedals loader does it (EV-152). Most likely | update mode every time |
| Note used up at the first start | nothing in the known part rules it out | update mode, except for a cut just after the first block: that needs View held |
| View does nothing on a damaged wheel | the known part never reads the two pins (EV-200) | as above, but that one cut needs an opened wheel |
| Blocks by number, or by order | the Tuner sends both in step, so stock works either way | no difference here |

All of these are guesses, built from behavior. None is the real loader.

### Every way it can go wrong

From `python -m openvelocity.vwheel.faults generated/openfw` (EV-215), about a minute and a half. A cell says what saves the
wheel. After each rescue, sending a good program was tried too, and worked.

| What goes wrong | Note kept, by number | Note kept, by order | Note used up, by number | Note used up, by order |
|---|---|---|---|---|
| no fault | works | works | works | works |
| computer or its app stops halfway, or the cable comes out | update mode | update mode | update mode | update mode |
| power cut during the erase | update mode | update mode | update mode | update mode |
| power cut in the first page's erase | update mode | update mode | hold View | hold View |
| power cut after the first block | update mode | update mode | hold View | hold View |
| power cut halfway | update mode | update mode | update mode | update mode |
| power cut before the last block | update mode | update mode | update mode | update mode |
| power cut while finishing | works | works | works | works |
| power cut halfway, and again during the repair | update mode | update mode | update mode | update mode |
| one of the first blocks lost, nobody notices | hold View | hold View | hold View | hold View |
| a later block lost, nobody notices | update mode | update mode | update mode | update mode |
| one block sent twice | works | hold View | works | hold View |
| one bit wrong in the file | update mode | update mode | update mode | update mode |
| only half a file | update mode | update mode | update mode | update mode |
| the panel's program sent to the main chip | hold View | hold View | hold View | hold View |
| a whole program that hangs at once | hold View | hold View | hold View | hold View |

- **Read "Menu and View" as "hold View while plugging in USB"** (EV-324). That it works with a broken main program is a guess (A-23).
  If it doesn't, read it as "open the wheel".
- Four rows end there, or can, although nobody cut the power and whatever the loader does with its note. So the sender must check
  the file first, never send a block twice or skip one, and never send "finish" after a missing reply.
- Not covered: a program made for other hardware (PS5), faults in the motor chip or radio, and what a damaged program
  might do to the rest of the chip before it is stopped.

**Checked on the wheel:** after entering by button, a full power-off brings the normal program back (EV-324). Not checked: the same
after an update was cut off, because that needs an update.

## Which part to change first

The main program (part 4). It gets rewritten in any update, and the SELECT latch lives there.
A first patch is built and tested in simulation: [firmware patches](../../tools/firmware-patch/README.md).
We have not found the power button in the main or panel program (EV-154), so changing what it does
needs more work.

## Our install and return tool

`src/openvelocity/installer.py` installs our main program and puts stock back, on a simulated wheel. `real_link.py` is its connection to a real one, under [decision 0012](../decisions/0012-first-install.md): only the owner runs it. To watch it work, with the power cut halfway:

```powershell
python openfw/build.py generated/openfw
python -m openvelocity.installer generated/openfw/main.bin --fault cut
```

- It starts only with a stock 1.92 copy that matches the archive's record, and only on a wheel that runs
  stock 1.92 or our program.
- It writes the main chip and nothing else.
- Before touching the wheel it leaves a note on disk. After a power cut, running it again carries on.
- When a reply is missing it starts over from the erase, three times at most, and never sends "finish".
- `inspect` says what is on the wheel and what would be sent, and changes nothing.
- Before our program is replaced, its settings are saved next to the note. They go back when it returns. Stock's own
  settings are not saved: we don't know how to read them.
- Afterwards it checks that the wheel names the build that was sent. Nothing can read the wheel's memory back,
  but our program checks its own sum at every start.
- `report` writes a file for whoever helps, without serial numbers or folder names.

`python -m openvelocity.vwheel.install generated/openfw --cut` plays the same against the virtual wheel, where the
tool has to find everything out over USB (EV-220). `--faults` tries power cuts, a crashed app, and lost or damaged
messages, and then does only what the tool says. That was enough every time, except when a power cut hits the first
page and the loader neither keeps its note nor listens to View (EV-221). With `--stock FILE` the wheel starts out with the real
stock programs, and stock goes into update mode and comes back by itself (EV-230). Without it, our own program behind stock's USB number
plays stock. `--silent` is a loader that never answers (EV-231).

What was open before it met a real wheel (EV-198):

1. Does the base loader answer every packet? **Yes**, radio included, and twice after an erase (EV-340, EV-341). Its answers have
   8 bytes where its descriptor announces 9, so Windows may hide them from programs. Our tool takes them from the USB recorder
   (`cable.py`), which caught them all. Without an answer the tool stops right after the erase, and the stock Tuner has to put stock
   back. Simulated: that works (EV-231).
2. Does the loader stay in update mode after a power cut, and does holding View open it when the main program is damaged?
3. Which stock version a wheel runs. Ours names itself ([decision 0009](../decisions/0009-recognising-our-firmware.md)); stock's version is its USB release number (EV-073), and the tool refuses any but 1.92.
4. The owner's yes for each flash. Decision 0003 is accepted but leaves flashing to a review of its own.
