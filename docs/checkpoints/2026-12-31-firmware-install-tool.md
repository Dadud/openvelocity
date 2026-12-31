# 2026-12-31: firmware, install and return tool

- **Branch:** `main`
- **Author:** claude-agent

Offline work only. Nothing was sent to a wheel, and the tool refuses a real one.

## Findings

- EV-198: in simulation, installing and going back survive a power cut or a lost message at any step.

## Changed

- `src/openvelocity/installer.py`: the tool, and a rehearsal to watch it.
  [How it works and what it still needs](../protocol/firmware-update.md#our-install-and-return-tool).

## Verified

- Rehearsed with the real 1.92 stock package and our real build: undisturbed, with a power cut, with a lost
  message, and with a loader that forgets. Stock came back byte for byte each time.

## Open

- The companion app doesn't offer it yet.
- If the base loader never answers packets, the tool can't be used as it is.
- Next: our main program against the stock panel program, simulated.
