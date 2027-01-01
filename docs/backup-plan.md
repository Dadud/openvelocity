# Read-only backup of the wheel

Goal: a byte-exact copy of as many chips as possible, and the missing 5.6 KB of the base loader, before any flash
([decision 0010](decisions/0010-no-spare-wheel.md)).

**Steps 4 to 7 are on hold.** They need a debug probe, and on 2026-12-31 the owner chose not to get one. So there is no chip backup,
and none is planned. Step 1 is done for the Windows apps; steps 2 and 3 need no probe.

## Rules for every step

1. Read only. No flashing, erasing, update mode, settings or test commands.
2. **Never unlock a chip or clear its read protection.** That erases it, and with it the only copy of the missing loader.
   If a tool offers "unprotect", "unlock", "erase" or "disable read protection", cancel.
3. Ask for the lock state first. Locked means stop, not try another way.
4. The owner does the physical work and says yes to each hardware step.
5. Read-outs, captures, serial numbers and chip numbers stay out of git. Hashes of a read-out stay private too, because
   its settings can hold device numbers.

## Steps, safest first

| # | Step | Opens the wheel? | Could give | State |
|---|---|---|---|---|
| 1 | Search every stock Tuner package for a copy of the base loader | No | The missing 5.6 KB, if we're lucky | **Done for the Windows apps 1.1.0.0, 1.1.13.0 and 1.1.15.0: nothing** (EV-328). The Android app is not checked |
| 2 | Record normal use of the stock Tuner ([capture plan](protocol/capture-plan.md)) | No | What the Tuner asks the wheel. No chip contents | The recorder works. A stock reinstall is recorded (EV-340); normal use is not |
| 3 | List what the wheel announces over Bluetooth, from a phone, without pairing or writing | No | Names and services. No chip contents | Not started |
| 4 | Read the rim chip through its labelled header | The rim only | A copy of the rim, its loader included, and practice | On hold: needs a debug probe |
| 5 | Photograph the opened base, both sides of each board | The base | Chip markings (U-06, A-01) and where the pads are | After step 4 |
| 6 | Ask the main chip for its lock state, then read it if it is open | The base, with soldering | **The missing loader, the settings, a full copy** | Pads not identified |
| 7 | The same for the panel, motor and radio chips | The base and panel | The rest of the copy | After step 6 |

## Tools

- **A CH341A can't do steps 4, 6 or 7.** Its interfaces are serial, SPI and I²C. These chips are read over a debug link (SWD, or
  WCH's own two-wire link), which needs a debug probe. Many black CH341A boards also drive their data pins at 5 V
  with the jumper on 3.3 V (EV-323). Don't connect one to the wheel.
- **A WCH-LinkE** should cover both families: it has a RISC-V mode for WCH chips and an ARM mode for the others (EV-323).
  Whether it reads these exact chips is untested.
- All known pads are 3.3 V. Connect ground, data and clock. Leave the probe's supply pin off while the board has its own power.

## The rim (step 4)

The FCC photos of the rim, filed as XGB-231103TW, show a four-hole header on the back of its board, labelled GND, SWDIO,
SWCLK and 3V3, with pads USB5V and BOOT0 near it (EV-322). The rim is a chip of its own with radio contact to the base, so a mistake
there can't stop the base. It can still ruin the rim, and there is only one.

Nothing may be pulled to BOOT0. Lock state first, then two read-outs, which must be identical. The part from `0x08008000` must
match the stock rim file if the rim has version 1.02. That match shows the read-out is real.

## The main chip (step 6)

Before anything is connected: adapter and USB unplugged, a wait for the large capacitors, and the **motor leads unplugged**. A
halted main chip could otherwise leave the motor pushing.

The chip behaves like an STM32F103 but is probably a clone (A-01), so these addresses are expected, not confirmed:

| Read | Address | Tells us |
|---|---|---|
| Chip kind | `0xe0042000` | Which chip answers |
| Lock state | `0x4002201c`, bit 1 | 1 means locked: stop |
| Option bytes | `0x1ffff800`, 16 bytes | Lock and start-up settings |
| Flash | from `0x08000000`, size from `0x1ffff7e0` | The copy |

The probe connects while reset is held, so the stock program never starts. Use only tools that read on request, with the commands written
out beforehand. No programs that offer to fix a locked chip.

**Is the copy good?** Two read-outs are identical. Loader bytes from `0x080043a4` match the copy in the PC file (EV-151), and the
main program matches stock 1.92. Then the first 5.6 KB can be trusted, and the stand-in loader in `vwheel/loader.py` can be checked
against it.

## If the main chip is locked

Then the missing loader can't be read, and its behavior stays a guess. Step 1 has found nothing so far, so what is left is a flash with those
guesses open. The owner decides that with the facts in hand.
