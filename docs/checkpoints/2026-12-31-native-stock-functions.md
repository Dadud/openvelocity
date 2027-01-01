# 2026-12-31: native, every stock function listed

- **Branch:** `claude/project-thread-dt29ms`
- **Author:** claude-agent

Read from files only. Nothing was sent to a wheel, nothing was run.

## Findings

- EV-250: **the radio sends the 55-byte messages**, by itself. Rim and pedals should reach our main program on a first flash (A-04, A-05).
- EV-256: **the motor chip has no time limit** when the main chip goes silent. An endless effect keeps its force.
- EV-258: when its own supply sags, the motor chip restarts itself. A candidate for the shut-offs, not proven. A first version of
  this page said it stops for ever; a review caught it. The decompiler leaves out the write that restarts the chip.
- EV-254: the Wi-Fi port is UART4. EV-251, EV-253: the rim's link and inputs.
- EV-262: pedals 1.04 rewrites its own loader at start when it differs.
- EV-264, EV-265: PC 1.92 against PS5 0.14, and what the image inside the base file is.

## Changed

- [Function lists](../firmware/functions/README.md) for ten programs, with a count of what was and wasn't read.
- `MapImage.java` and `functions.py` in `tools/native-analysis/`.
- Start order, switch-off, interrupts and saved data on each chip page. B-05, B-08, B-11 and B-19 left the backlog.

## Verified

- File hashes match the archive's list. The addresses, sizes and call lists come straight from the tool's output.
- `test_native_functions.py` checks the matching on made-up programs, with a planted change.

## Open

- Older PC versions (B-14) and the supply monitor (B-21).
- 871 functions in the radio program, nearly all the maker's library, are not read.
- Names and roles come from one reader. Nobody has checked them a second time.
