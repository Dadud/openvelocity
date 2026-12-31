# Audit of 2026-12-31: contradictions and corrections

Method: read every document, evidence row, test and simulator; compare them with each other and
with the code; run the suite; check the interpreter against an independent one. The private
archive was not available, so nothing here re-reads stock code. Where that is needed, the row says so.

The audit started from commit `9394aec`. Six commits that were still on the owner's PC arrived during it and had already
fixed the code side of C-01 and C-02 (`eb198ef`).

## Corrections

### C-01 The update simulator modelled a fact that had been withdrawn
- **Previous assumption:** entering update mode always erases the end of the main program (EV-150).
- **Evidence:** EV-164: that is the console path. In PC mode nothing is erased.
- **Corrected:** the mode decides. PC mode must be the default case.
- **Docs:** firmware-update was right already. **Code:** `updater_sim`. **Tests:** `test_entering_update_mode_damages_the_main_program` passed because it repeated the old belief.
- **Fixed in** `eb198ef`: PC mode erases nothing on entry. **Still uncertain:** what the loader does with either saved flag (A-20).

### C-02 Simulated recovery always succeeded because it was written that way
- **Previous assumption:** after any disconnect the wheel stays in the loader.
- **Evidence:** `BootDevice.power_cycle` did nothing except reconnect. The test then "proved" recovery. The only basis is the pedals loader (EV-152); the base loader's decision is missing (EV-176).
- **Corrected:** the outcome depends on an unknown rule, so results must be given for each candidate rule, and count as recovered only if every candidate allows it.
- **Docs:** hardware-recovery (labelled inferred, correctly). **Code:** `updater_sim`. **Tests:** `test_disconnect_anywhere_can_be_resumed_and_reverted`.
- **Fixed in** `eb198ef`: a power cut and a lost packet at every step, for each guess about the loader (EV-195). **Still uncertain:** A-20 to A-23.

### C-03 The interpreter both sides run on had never been checked
- **Previous assumption:** same result on both sides means same behavior.
- **Evidence:** stock and our code ran on the same hand-written interpreter, tested with hand-assembled cases by its author. An error in it could cancel out.
- **Corrected:** compared with Unicorn (QEMU's CPU code). Over 99% of the distinct instructions in both our programs could be compared, and all gave the same registers, flags, floats and memory. Exclusive loads and stores, some vector stores, SSAT16 and preload hints were silently run as something else; they are now refused or, for hints, ignored.
- **Code:** `thumb_sim`. **Tests:** `test_thumb_sim_oracle.py`, which also shows it notices a planted fault.
- **Follow-up:** owner reruns the 19 private tests. **Still uncertain:** none for our firmware's instructions; stock images contain others we could not list here.

### C-04 "The radio sends the 55-byte frame" was a guess that became a fact
- **Previous assumption:** part4-main, the firmware and its tests name the radio as USART3's other end.
- **Evidence:** EV-141 calls the sender an unknown aggregator. EV-142 finds only 64-byte messages in the radio program.
- **Corrected:** inferred (A-04). The layout itself is verified from the receiving side.
- **Docs:** part4-main. **Code:** names only. **Follow-up:** search the radio image for a 55-byte sender.

### C-05 The Wi-Fi link is described at an address that belongs to another port
- **Previous assumption:** bus-topology: "ARM UART4 to Wi-Fi", sending through `0x40004400+4`.
- **Evidence:** `0x40004400` is USART2, which EV-170 shows is the display. UART4 is `0x40004c00`.
- **Corrected:** Wi-Fi's port is unknown (U-05).
- **Docs:** bus-topology, research-plan. **Code, tests:** none. **Follow-up:** re-read `FUN_0801e04c` in the archive.

### C-06 A chip was identified from its test pads
- **Previous assumption:** hardware-recovery: the `146666G_Y2065` board is "strongly RP2040-class".
- **Evidence:** package outline, a 12 MHz crystal and pad names only. CK and DIO are used by most ARM chips. No RP2040 image exists in the update files.
- **Corrected:** unknown. The recovery route built on it is withdrawn until the marking is read (U-06).
- **Docs:** hardware-recovery. **Code, tests:** none.

### C-07 The shifter had two load addresses
- **Previous assumption:** `0x08014000` in hardware-matrix and firmware-map (EV-007); `0x08010000` in shifter and firmware-build (EV-121).
- **Evidence:** the later analysis at `0x08010000` decompiled 251 functions without failures. The first was a guess from the reset address alone.
- **Corrected:** `0x08010000`. **Still uncertain:** read, not observed.

### C-08 The motor chip was still called STM32F1-class
- **Evidence:** EV-158: floating point and four converters rule that out. **Corrected:** not an STM32F1; N32G455 inferred.
- **Docs:** hardware-matrix never listed the base's four processors at all; it does now.

### C-09 "No write path" and `writer.py`
- **Previous assumption:** safety says the package contains no write path; `writer.py` builds write messages.
- **Corrected:** there is no way to *send* one. `writer.py` has a simulator transport only. The rule is about sending, and now says so.
- **Docs:** safety, AGENTS.

### C-10 Rules that blocked allowed work, or that the project's own tests broke
- AGENTS rule 5 forbade building undocumented reports "even in tests". The firmware tests must do that to feed simulated chips. The danger is sending them, so the rule now covers sending.
- The research plan put motor work in a last phase and called firmware a stretch goal. Offline motor analysis and simulation carry no hardware risk and are core work.
- "Archive work is owner-run only" made agents idle. It now means: prepare the exact command, and go on with something else.
- Kept without change: no writes to a wheel, no motor activation, no flashing, no bypassing of authentication, nothing proprietary in git.

### C-11 Three task lists
- **Before:** STATUS, ROADMAP and section 7 of the research roadmap each ranked work, and disagreed. ROADMAP still called the update simulator open. The research plan was closed but read as current.
- **Corrected:** [backlog.md](../backlog.md) is the only task list.

### C-12 Links listed as unknown after they had been found
- bus-topology still listed the partners of USART1 and USART2 as unknown. EV-161 and EV-162 (motor chip) and EV-170 (display) settled both.

### C-13 Recovery notes from before the update path was known
- recovery.md listed update-mode entry as unknown. EV-109, EV-148, EV-149 and EV-164 describe it.

## Claims checked and kept

- Steering, pedal, paddle and button positions: owner tests (EV-079 to EV-092, EV-138). These, versions and the profile slot are the only behavior confirmed on a wheel.
- The motor bench's wording: it says "requested force" everywhere and models no motor.
- The board models found real faults: earlier checkpoints list bugs planted by hand. `tests/monkey.py` now makes such runs repeatable.

## Circular tests

| Test | Why it proves less than it seems |
|---|---|
| Recovery tests in `test_updater_sim.py` | C-01, C-02 |
| `Motor` in `test_main_force.py` | Written from the same notes as the firmware. Its results count only through `test_stock_motor_ends_up_with_the_same_effects`, which needs the private file |
| `Panel` in `test_main_menu.py` | As above, for the display. There is no independent reference for the display's own behavior |
| Radio frames in `test_main_firmware.py` | The layout comes from stock's receiver; rate and spacing are invented (A-06) |
| `dashboard.py` packages checked by our parsers | Same authors, same notes. Whether a panel accepts them is unknown |
