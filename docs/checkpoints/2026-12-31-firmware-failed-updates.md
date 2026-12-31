# 2026-12-31: firmware, updates that go wrong

- **Branch:** `main`
- **Author:** claude-agent

Offline work only. Nothing was sent to a wheel.

## Findings

- EV-194: most lost blocks used to leave our program running damaged. Now it notices.
- EV-195: two facts about the loader decide whether an interrupted update is safe.
  [The results in one table](../protocol/firmware-update.md#when-an-update-goes-wrong).

## Changed

- `openfw/main/recovery.c`: a self-check before anything else runs. `build.py` adds the number it compares with.
- `openvelocity.updater_sim`: guesses about the loader are options, and `explore` tries a fault at every
  packet for each. PC mode no longer erases anything on entry (EV-164).

## Verified

- Each of the 274 blocks blanked in turn on the simulated board.
- The sweep's shortcuts agree with faults played packet by packet.

## Open

- **Does the loader stay in update mode after a power cut, and does Menu + View open it?** Only a spare
  wheel can tell.
- Whether the loader replies to every packet, and goes by block numbers.
- Seven blocks of our program hold the check itself. Losing one of those isn't noticed.
- Next: the install and return tool, simulated.
