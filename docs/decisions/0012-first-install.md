# Decision 0012: a real connection for the install tool, and the first install

Date: 2027-01-01 · Status: **accepted by the owner** on 2027-01-01 ("Yes, build it"). This is the safety review that [decision 0003](0003-allowlisted-write-path.md) (point 3) and
[safety](../safety.md) ask for before anything may write to a real wheel. Accepting it
allowed the code, `src/openvelocity/real_link.py`. **Each run on the wheel still needs the owner's own yes**, and only the owner runs it.

## Context

The owner wants to go to a real install, has no spare wheel ([0010](0010-no-spare-wheel.md)), and accepted on 2027-01-01 that it could cost
the only one. When this was written, the install tool worked on the virtual wheel only (EV-230).

## What the connection may do

| Rule | How it is kept |
|---|---|
| Sends three kinds of message only: enter update mode, erase and write the **main chip's** program, finish | Every packet is compared with the planned list right before it leaves. Motor, radio and panel tags are refused there again |
| Talks to one wheel | Exactly one device, `10F5:7077` at release 1.92, `10F5:7078` at release 0.32 with the lengths of EV-249, or ours. Anything else, or two of them: stop |
| Never by accident | Dry run is the default. Writing takes `--write` and typing a sentence shown on the screen |
| Nothing starts without the way back | The stock copy is checked against the archive's record first |
| Only approved files | The stock file, stock with its one changed figure, and our build are named by their SHA-256 in the code |
| No other program in between | The stock Tuner must be closed, and update mode is opened for this tool alone |
| Hears the wheel | Answers come from the USB recorder, because Windows may hide them (EV-341). It listens only. If it doesn't hear the wheel, update mode isn't asked for, and nothing is erased |
| Stops instead of guessing | The first block waits until the wheel says its erase is done (EV-341). A refusal: stop. A missing reply: start over from the erase, three times at most, then stop without "finish" |
| One file can write | `tests/test_no_write_paths.py` allows that file and no other |
| No other job | It can't change settings, motor values or calibration, and can't read the wheel's memory |

It does not touch the motor, radio, panel, rim or screen programs, or the loader. It bypasses nothing: if the wheel refuses our program, we stop.

## Order, so that the riskiest step comes last

1. **Stock over stock, with the vendor's own Tuner, while USBPcap records.** The vendor supports this. It shows that this wheel takes an
   update and comes back, and whether the loader answers each packet (unknowns 4 and 9 in [first flash](../first-flash.md)). The recording
   stays private. Its own risk: a power cut.
2. Compare the recording with what our tool would send and expect. Any difference: stop, fix, rehearse again.
3. **Stock main program with our tool.** The same bytes the wheel already has, so only our tool is new.
   Done on 2027-01-01 (EV-344).
   - **Then stock with one changed figure on the dash** (the owner's idea, 2027-01-01). It asks the wheel one question alone: does it start
     a main program that isn't the maker's (unknown 3)? Made from the owner's file each time, pinned by its own SHA-256, with its own sentence to type.
4. **Our main program with our tool.**
5. **Stock again with our tool,** or with the stock Tuner.

Each step is a go or a no-go for the next.

## What stays a risk

- If our program doesn't start, holding View is the way back. Seen on a working wheel only (EV-324).
- The loader may refuse our program after erasing stock. Then the Tuner has to put stock back.
- A power cut in the first seconds may need an opened wheel ([results](../protocol/firmware-update.md#when-an-update-goes-wrong)).
- There is no backup of any chip.

## USB number

The first install keeps the test number `1209:0001`. It is meant for private tests, and this is one. A public release needs our own
([0009](0009-recognising-our-firmware.md#the-usb-number)).
