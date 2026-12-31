# Decision 0008: a second emulator, for tests only

Date: 2026-12-31 · Status: accepted (test dependency, nothing shipped)

## Context

Every "same as stock" result runs both programs on our own instruction interpreter, `thumb_sim`. A mistake in it
could cancel out and nobody would notice.

## Decision

`tests/test_thumb_sim_oracle.py` compares it with [Unicorn](https://www.unicorn-engine.org/), QEMU's processor code as a
library, and picks instructions with Capstone. Both are in the `dev` extra with pinned versions. The test is skipped if they are missing.

Unicorn is GPL-2.0. We only run it in tests; no code of ours contains or ships it. Capstone is BSD.

We keep our own interpreter for everything else: it needs no dependency, refuses what it doesn't know, and is easy to stop at
any instruction, which the virtual wheel relies on.
