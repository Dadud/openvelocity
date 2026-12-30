# AGENTS.md — operating rules for any coding agent working in this repo

Other agents and people may be working in this repository at the same time as you. Read
`docs/STATUS.md` first, then `docs/code-map.md`, then `git status`. Follow
[CONTRIBUTING.md](CONTRIBUTING.md) for claiming work, branches, evidence IDs, checkpoints
and pull requests.

## Hard rules

1. **Read-only hardware posture.** Never send HID reports to the device, never enter
   bootloader/update mode, never write device configuration. The package has no write
   path by design — do not add one without a separately approved safety review
   (`docs/safety.md`).
2. **The firmware archive is read-only.** The owner's local archive (set by `--archive`,
   `OPENVELOCITY_ARCHIVE` or `config.local.toml`) is evidence. Never modify, move, or
   re-flash anything in it. Copy nothing binary into this repo.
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

## Working alongside other agents

- **Claim before you start.** Take an open issue or a P1 item from `docs/STATUS.md`, and
  comment on the issue with your branch name. Don't start work someone else has claimed.
- **For now, the owner works straight on `main` without pull requests** (decided 2026-12-30,
  until the first release). An agent the owner has told to do so may commit and push to `main` with
  tests green. Everyone else, and everyone once this line is removed, follows the rules below.
- **One area, one branch, one PR.** Name branches `<area>/<short-topic>` using the areas
  in `docs/code-map.md`. Branch from the latest `origin/main`; never commit to `main`.
  This holds for agents on the owner's own machine with push access too.
- **Don't edit shared logs in place.** Record progress in a new file under
  `docs/checkpoints/`. Touch `docs/STATUS.md` only when the current state changes.
- **Evidence IDs:** take the next free `EV-NNN` after the highest on `main`; if it
  collides after a rebase, renumber only your own new rows.
- **CI checks the shared files:** `tests/test_docs.py` fails on a malformed STATUS,
  an unindexed or badly named checkpoint, or an incomplete new evidence row.
- **Rebase and retest before opening a PR.** Run `python -m pytest`. Leave merging to the
  owner.
- **Stop and hand back** anything that needs the physical wheel or the private archive;
  describe the exact command for the owner to run.

## Commands

```bash
python -m pytest                                   # full test suite (synthetic only)
python -m openvelocity doctor                      # env/archive/device health
python -m openvelocity manifest verify             # re-hash archive vs MANIFEST.txt
python -m openvelocity --json manifest json        # machine-readable inventory
python -m openvelocity inspect FILE [FILE...]      # image inspection
python -m openvelocity capture decode CAP.jsonl    # strict capture decode
python -m openvelocity capture replay CAP.jsonl    # offline input-only replay
python -m openvelocity.usb_capture CAP.pcapng OUT.jsonl  # native USB capture -> JSONL
python -m openvelocity netmeta DLL [--xref]        # .NET facts (needs dnfile)
tools/inventory/run_inventory.py --json generated/inventory.json
```

Display and Tuner-resource modules not yet in the CLI are listed in
[`docs/code-map.md`](docs/code-map.md#running-modules-directly).

## Where things live

- Current state and priorities: `docs/STATUS.md`
- Code areas, tests and docs per area: `docs/code-map.md`
- Checkpoint history: `docs/checkpoints/` (one file per checkpoint)
- Evidence register: `docs/evidence.tsv` (append rows; never rewrite old ones)
- Architecture facts + unknowns: `docs/hardware-matrix.md`, `docs/firmware-map.md`
- Decision records: `docs/decisions/`
- Analysis outputs: `generated/` (gitignored, regenerable)
