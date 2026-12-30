# AGENTS.md — operating rules for any coding agent working in this repo

Read `docs/STATUS.md` first, then `git status`. Work one coherent change at a time; run
`python -m pytest` before committing; update `docs/STATUS.md` at every checkpoint.

## Hard rules

1. **Read-only hardware posture.** Never send HID reports to the device, never enter
   bootloader/update mode, never write device configuration. The package has no write
   path by design — do not add one without a separately approved safety review
   (`docs/safety.md`).
2. **The firmware archive is read-only.** `D:/Projects/velocityone-firmware/` is evidence.
   Never modify, move, or re-flash anything in it. Copy nothing binary into this repo.
3. **No proprietary material in git.** No vendor binaries, decompiled source, device
   serials, capture files, or machine secrets. Hashes, sizes, string literals, and
   independently authored analyses are fine. Capture/device data is masked by default
   (`openvelocity.devices.mask_serials`).
4. **Evidence discipline.** Every protocol/architecture claim goes in `docs/evidence.tsv`
   with artifact hash, offset/frame, command, and confidence (`verified` / `observed` /
   `inferred` / `unknown`). Embedded library strings are family hints, not chip IDs.
   MD5 is vendor checksum metadata, not authentication evidence.
5. **No guessed writes.** Undocumented output reports must never be constructed, even in
   tests, except as explicitly-labeled malformed-input fixtures for parser rejection.
6. **PS5/KD3 payloads are comparison material only.** Keep them segregated in analysis
   output; never treat them as flash candidates for the PC/Xbox Race.
7. **Offline first.** Prefer stdlib; pin extra dependencies in `pyproject.toml` extras and
   record why in `docs/decisions/`. Hardware claims only from supervised owner-run tests.
8. **Motor safety.** Any motor-control work stays in simulation/unpowered analysis until
   the Phase 6 hard safety gate is met. Never perform energized motor tests autonomously.

## Commands

```bash
python -m pytest                                   # full test suite (synthetic only)
python -m openvelocity doctor                      # env/archive/device health
python -m openvelocity manifest verify             # re-hash archive vs MANIFEST.txt
python -m openvelocity --json manifest json        # machine-readable inventory
python -m openvelocity inspect FILE [FILE...]      # image inspection
python -m openvelocity capture decode CAP.jsonl    # strict capture decode
python -m openvelocity netmeta DLL [--xref]        # .NET facts (needs dnfile)
tools/inventory/run_inventory.py --json generated/inventory.json
```

## Where things live

- Evidence register: `docs/evidence.tsv` (append rows; never rewrite old ones)
- Architecture facts + unknowns: `docs/hardware-matrix.md`, `docs/firmware-map.md`
- Session log: `docs/STATUS.md`; decision records: `docs/decisions/`
- Analysis outputs: `generated/` (gitignored, regenerable)
