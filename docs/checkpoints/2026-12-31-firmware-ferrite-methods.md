# 2026-12-31: firmware, methods taken from Ferrite

- **Branch:** `main`
- **Author:** claude-agent

Offline work only. Nothing was sent to a wheel, and the firmware itself didn't change.

## Findings

- EV-196: how the Ferrite radio firmware was made, as far as its public files show.
- EV-197: what our compiled programs can write, and how much stack they need.

## Changed

- [How we work](../methods.md): Ferrite's methods, and what we do with each.
- `openfw/RULES.md`: 20 numbered rules, each with its tests. A test checks the list.
- `openfw/check.py`: reads the compiled programs for forbidden writes, pointer calls and stack.
- `tests/monkey.py`: random use of the simulated main chip, with failures cut down to a few steps.

## Verified

- Ten bugs planted in the main program were each found within three random runs.
- Eight faults planted for the check are caught. Two were missed at first and led to fixes in the check.

## Open

- Stores through pointers can't all be followed. They are only covered when they run in simulation.
- The panel program has no random use yet.
- A first program that only looks, for a spare wheel: not designed. Flashing it needs the owner's yes.
- Next: the install and return tool, simulated.
