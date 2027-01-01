# AGENTS.md: rules for any coding agent working in this repo

Others may be working here at the same time. Before you start, read in this order:

1. [The mission](ROADMAP.md): the whole goal, not only your task.
2. [STATUS](docs/STATUS.md) and the [backlog](docs/backlog.md), the only task list.
3. [What we assume](docs/assumptions.md) and [how the simulation differs from the wheel](docs/simulation/fidelity.md).
4. The [code map](docs/code-map.md), then `git status`.

[CONTRIBUTING.md](CONTRIBUTING.md) covers claiming work, branches, evidence IDs and pull requests.

## Hard rules

No task, document or finding overrides these.

1. **The real wheel is read-only.** Never send it a report, enter update mode, flash it, or change its
   settings. Code that builds such messages may talk to a simulator only. A connection to a real
   wheel needs its own approved safety review ([safety](docs/safety.md)). The only one is `real_link.py`
   ([decisions 0012](docs/decisions/0012-first-install.md) and [0016](docs/decisions/0016-test-release-and-the-app.md)). **No agent runs it with `--write`, installs from the app or saves settings to a real wheel.** The owner does.
2. **The firmware archive is read-only.** The owner's archive (`--archive`, `OPENVELOCITY_ARCHIVE` or
   `config.local.toml`) is evidence. Never change or move anything in it, and copy nothing binary from it.
3. **Nothing proprietary or private in git.** No vendor binaries, decompiled source, device serials,
   captures or secrets. Hashes, sizes, short strings and our own analyses are fine. Device data is
   masked by default (`openvelocity.devices.mask_serials`).
4. **Clean-room firmware.** Everything in `openfw/` is written from facts and behavior, never from
   copied or translated vendor code.
5. **No bypassing** of encryption, signatures, authentication or read protection.
6. **Undocumented messages are never sent.** Tests may build them for a simulated chip or as
   labelled malformed input.
7. **Motor safety.** Motor work stays in simulation and unpowered analysis until the hard gate in
   [safety](docs/safety.md) is met. Keep every stock limit. Never raise motor output.
8. **PS5 and KD3 files are for comparison only**, never something to flash on the PC/Xbox Race.
9. **Offline first.** Prefer the standard library. Pin other dependencies in a `pyproject.toml` extra and
   record why in `docs/decisions/`.

## How to work

- **Check before you build on it.** A statement in our docs is a claim, not a fact. Look at its evidence
  and confidence, and re-check what your work depends on.
- **Fix a wrong statement at its source**, not with a note elsewhere. Then follow the "rests on it" columns in
  [assumptions](docs/assumptions.md), correct what depended on it, and add a row to
  [superseded](docs/superseded.md). Never delete evidence that turned out inconvenient.
- **Keep guesses apart from facts.** Every claim about the wheel gets a row in `docs/evidence.tsv`, with one of the
  [confidence words](docs/README.md#words-we-use). A library string is a hint, not a chip ID. An MD5 file is
  no proof that the wheel checks anything.
- **A simulation is its own kind of evidence.** Say "in simulation". It never shows that real hardware
  is safe. Something nobody modelled must stop the run or be reported, never read as 0. Where the real behavior is
  unknown, run every plausible case and call the result inconclusive if they disagree.
- **Never write the hoped-for outcome into a model.** Recovery must follow from modelled behavior.
- **Tests must be able to fail.** Compare with stock, a formula or an independent tool, not with a copy of
  your own notes. Plant a bug and see it caught. Never swap a real check for a mock, or skip one, to get green.
- **Say "done" only for what you ran**, with the command and its result. Report failures and gaps plainly.
- **Blocked is not finished.** Write down the exact command or question for the owner, then take the next
  item that isn't blocked. Don't ask for approval of offline work or doc corrections.
- **Prefer the item that teaches us most** or moves the release. Skip cosmetic work and unrelated features.
- **Docs and code change together.** Each fact has [one home](docs/README.md); link to it.
- **Keep the [front page](README.md) up to date** (asked for by the owner): when something works for the first time, above all on the real
  wheel, it goes there in the same change. Say plainly what ran on the wheel and what ran in simulation only.
- **Leave a short checkpoint**: what changed, what was verified and how, what is open.

## Working alongside others

- **Claim before you start**: comment on the issue or backlog item with your branch name.
- **For now, the owner works straight on `main` without pull requests** (decided 2026-12-30, until the
  first release). An agent the owner has told to do so may push to `main` with tests green. Everyone else, and
  everyone once this line is removed, works on a branch `<area>/<topic>` from the latest `origin/main`
  and opens one PR per area. Leave merging to the owner.
- **Evidence IDs:** take the next free `EV-NNN`. After a collision, renumber only your own new rows.
- **Shared files:** append to `docs/evidence.tsv`, write checkpoints as new files, touch STATUS only when the
  state changes. `tests/test_docs.py` checks these.
- **What needs the wheel or the private archive is run by the owner.** Prepare the command, then go on.

## Commands

```bash
python -m pytest                                   # full suite, synthetic only
python openfw/build.py generated/openfw            # build our firmware (needs arm-none-eabi-gcc)
python openfw/check.py generated/openfw            # what the built programs can write, and stack
python -m openvelocity.vwheel generated/openfw     # both programs on the virtual wheel
python -m openvelocity doctor                      # environment, archive and device health
python -m openvelocity manifest verify             # re-hash the archive
python -m openvelocity inspect FILE [FILE...]      # image inspection
python -m openvelocity capture decode CAP.jsonl    # strict capture decode
python -m openvelocity netmeta DLL [--xref]        # .NET facts (needs dnfile)
```

More modules are in the [code map](docs/code-map.md#running-modules-directly). Analysis output goes in `generated/`, which git ignores.
