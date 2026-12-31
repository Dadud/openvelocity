# How we work things out, and what we took from Ferrite

[Ferrite](https://github.com/FerriteFW/ferrite) is firmware written from scratch for a two-way radio, the
Radtel RT-950 Pro. It is the closest project to ours that has shipped: a closed device, its maker's loader, and a
companion app. Read on 2026-12-31 from its public repository, manual and blog (EV-196).

Its licence is noncommercial, so **we took methods and no code**. Its reverse engineering notes are in a
private folder; what is said here about them comes from comments and tools in the public code.

## How Ferrite did it

1. **Read the stock program** for each chip's start-up and message sequences. Code and tests name the stock
   function each fact came from, with its address.
2. **Copy the behaviour, not the code.** Driver tests compare the register writes with the ones stock makes.
3. **First program on a new model only looks.** It shows pins, inputs and chip IDs on the screen and can write
   nothing. A tool reads the compiled program to prove that.
4. **Measure what code can't show**: a radio receiver, a meter and a power supply on the bench, driven by a script.
5. **Write the behaviour down as numbered rules**, each with a test or a hand check.
6. **Try to break it**: random use, damaged input, power cuts at every byte. Failures shrink to a short
   recipe that is kept for ever.
7. **Back up first, install only through the maker's loader**, never touch the loader or factory calibration.

## What we do with each

| Method | In OpenVelocity |
|---|---|
| Facts with a source | Already: [evidence register](evidence.tsv) |
| Compare with stock | Already, and further: stock's own code runs next to ours in simulation |
| Power cuts at every step | Already: saved settings and updates |
| Numbered rules | **New:** [openfw/RULES.md](../openfw/RULES.md) |
| Prove what the compiled program can't do | **New:** `openfw/check.py` |
| Random use that shrinks failures | **New:** `tests/monkey.py` |
| Damaged input from outside, mixed with normal use | **New:** part of the same random use |
| First program only looks | **Later:** a design for a spare wheel, with the owner's yes for the flash |
| Scripted bench | **Later:** needs a spare wheel. Motor tests stay behind the safety gate |
| Whole-chip backup by a program of our own | **No.** Dropped by the owner. A backup would be read through debug pads |

## Using them

```powershell
python openfw/build.py generated/openfw
python openfw/check.py generated/openfw
python -m pytest tests/test_main_monkey.py
```

When random use breaks something, the test prints a short list of steps. Save it as a `.json` file in
`tests/monkey_found/`, fix the bug, and it is played on every run from then on.

**A tool that finds nothing proves nothing.** Plant a bug and see it caught before trusting either one. The
first version of the random use missed 7 of 10 planted bugs, and the first version of the check missed 2 of 8.
