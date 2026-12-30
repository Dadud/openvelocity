# Checkpoint — 2026-12-30 — complete Tuner write protocol (static)

**Session:** 2026-12-30 (Phase 1 — passive protocol evidence)
**Operator:** user-directed; work performed by Hermes agent.

## What this covers

The last offline gap in the Tuner protocol: the exact bytes of every host→wheel
command (EV-101, EV-102). Claude had decoded the read requests (EV-076) and the
base update sequence (EV-093); the state-changing commands (types `0x41`/`0xfd`)
and the display-update path were decoded here from the same assembly, using the
same offline CIL method (dnfile + dncil), extended with FieldRVA template
extraction (the fixed packet prefixes live as static array initializers, so they
can be read byte-for-byte from the metadata instead of reconstructed from IL).

## Results

- Full command table added to
  [`docs/protocol/tuner-report-layouts.md`](../protocol/tuner-report-layouts.md)
  (WriteProfile, slot select, both calibrations, reset, shift mode, boot mode,
  shifter file blocks, erase/firmware/finish in boot mode, and the three
  display-update commands).
- Report `0x24` turns out to be a **DGUS-to-display bridge**: `WriteUIPiece`
  wraps raw `5a a5 82` register-write frames with a small header. The wheelbase
  forwards display frames; it does not interpret them.
- Boot-mode entry is a command (`67 64` after an unlock call `0x060009ca(1)`),
  not a power-on state; the unlock call itself is still unidentified.
- Tool added: `tools/tuner-il/find_write_commands.py` (the working variant is
  the corrected reader: `CilMethodBodyReaderBytes` takes the bytes from the RVA,
  header included, not the post-header code).

## What this changes

Decision 0003 said allowlist entries need evidence that the stock Tuner sends
exactly these bytes in a normal settings flow. The bytes are now static
evidence; what remains for any future write is wire confirmation (reply
semantics, timing) via the owner-run capture — USBPcap's remaining purpose is
confirmation, not discovery.

Nothing was sent to the wheel. No vendor binaries were committed.

## Reproduce

```sh
python tools/tuner-il/find_write_commands.py   # corrected-reader variant
# and the FieldRVA extraction shown in the checkpoint session log
```
