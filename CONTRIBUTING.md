# Contributing

OpenVelocity is set up so several people and coding agents can work at once. This page
covers setup, how to pick up work without overlapping someone else, and how to land it.
Questions are welcome on [Discord](https://discord.gg/HzmYvY5Q6f). Agents should also read [AGENTS.md](AGENTS.md), which holds the hard rules.

Before anything else, read [STATUS](docs/STATUS.md) (where the project stands), the
[roadmap](ROADMAP.md), [which document holds what](docs/README.md), the [safety boundaries](docs/safety.md) and the
[code map](docs/code-map.md) (where each area lives).

## Setup

Python 3.10 or newer. No hardware and no firmware archive are needed for the test suite.

```sh
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
python -m pip install -e '.[dev]'
python -m pytest                # synthetic fixtures only
python -m openvelocity capture replay fixtures/synthetic-race-input.jsonl
```

Install `'.[dotnet]'` for `netmeta`. Commands that read the private archive need
`--archive PATH`, `OPENVELOCITY_ARCHIVE`, or a `config.local.toml` copied from
[`config.example.toml`](config.example.toml). `devices` and `info` run on Windows and Linux.

## Picking up work

1. **Find something.** Open GitHub issues, or the [backlog](docs/backlog.md), the only task list.
   If what you want to do has no issue yet, open one with the **Work item** template.
2. **Claim it.** Assign yourself or comment on the issue before you start, with the
   branch name you'll use. Agents working for the owner do this too. One owner per
   issue; if a claimed issue has had no branch activity for a few days, ask on the issue
   before taking it over.
3. **Keep it to one area.** Use one area from [the code map](docs/code-map.md#areas) per
   change. If work spans areas (say a new parser plus a CLI command), split it into
   separate issues and PRs, and land the lower layer first.
4. **Branch from the latest `main`:** `git switch -c <area>/<short-topic> origin/main`,
   for example `protocol/usbpcap-converter` or `display/page-cli`.

Work that needs the physical wheel or the private archive is **run by the owner**. Prepare the exact command and a
synthetic test, note it in the backlog, and go on with something else. It never blocks offline work.

## Making the change

- Keep changes small: one coherent change per PR.
- Put logic in its own module under `src/openvelocity/` and keep `cli.py` to argument
  wiring. Prefer the standard library; pin any extra dependency in a `pyproject.toml`
  extra and record why in `docs/decisions/`.
- Add a synthetic regression fixture where practical. Tests must never need vendor files
  or hardware.
- Run `python -m pytest` before every push. Tests of our firmware need `arm-none-eabi-gcc` (Ubuntu: `gcc-arm-none-eabi`)
  and are skipped without it, so say in the PR whether they ran.
- A new test must be able to fail. Compare with stock, a formula or an independent tool, and plant a bug to see it caught.
- Simulation results follow the [fidelity page](docs/simulation/fidelity.md): name what was not modelled, and don't turn
  an unknown into a pass.

### Correcting something we had wrong

1. Fix it where it lives ([list](docs/README.md)). Evidence rows are never edited; add one that corrects the old one.
2. Look it up in [assumptions](docs/assumptions.md) and correct the docs, code and tests that rest on it.
3. Add a row to [superseded](docs/superseded.md): what we said, what holds now, why.

### Evidence IDs

Every protocol or architecture claim gets a row in [`docs/evidence.tsv`](docs/evidence.tsv)
with artifact hash, offset or frame, command and confidence (`verified`, `observed`,
`inferred` or `unknown`).

- Fill all ten columns. Start the confidence cell with `verified`, `observed`,
  `inferred` or `unknown`; add detail after it if needed. Dates are `YYYY-MM-DD`.
- Append rows at the end; never edit or renumber merged rows. To correct one, add a new
  row that says which ID it supersedes.
- Take the next number after the highest ID on `main` when you start.
- If `main` gains the same ID before you merge, renumber **your own new rows** (and their
  mentions in your branch) to follow the new highest ID. `tests/test_docs.py` fails on
  duplicate IDs, so CI catches a collision.

### Recording progress

- Add a checkpoint file under [`docs/checkpoints/`](docs/checkpoints/README.md) in the
  same branch: one file per checkpoint, never appended to someone else's.
- Update [`docs/STATUS.md`](docs/STATUS.md) only if the current state changed (a gate, a
  blocker, the priorities or the "Last verified" counts).
- Add one line to `CHANGELOG.md` under **Unreleased**, in your area's section.

## Landing it

1. Rebase on the latest `main` (`git fetch origin && git rebase origin/main`) and rerun
   the tests. Resolve conflicts in shared files by keeping both sides; see the rules in
   [the code map](docs/code-map.md#shared-files-that-many-changes-touch).
2. Open a pull request and fill in the template, linking the issue (`Closes #N`).
3. CI ("Offline checks") must pass: the app on Windows with the oldest and newest Python we support, and the firmware on
   simulated chips once, on Ubuntu. A pull request that only changes documents skips the firmware part.
   Tests that compare with stock need the private archive, so CI skips them: the owner runs those.
4. The owner reviews and merges. Don't merge your own PR or push to `main` directly. (Until
   the first release, the owner and agents they direct commit to `main`; see [AGENTS](AGENTS.md).)

## What never goes in the repository

For hardware claims, give the exact variant, OS, reproduction steps and evidence reference.
Distinguish observations from hypotheses and static references from runtime behavior.

Do not post vendor binaries, device serials or instance paths, credentials, decompiled
source or raw captures. Use synthetic fixtures and sanitized summaries instead. Do not
collect evidence by flashing firmware, guessing writes or running powered motor tests.

## AI assistance

The initial implementation used AI assistance. Contributors should disclose substantive AI
assistance in their change description and review and test the resulting work.
