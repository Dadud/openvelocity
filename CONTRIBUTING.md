# Contributing

Start with [the roadmap](ROADMAP.md), [status](docs/STATUS.md), and [safety boundaries](docs/safety.md). Keep changes small. Add a synthetic regression fixture where practical and run `python -m pip install -e '.[dev]'` followed by `python -m pytest`.

For hardware claims, give the exact variant, OS, reproduction steps, and evidence reference. Distinguish observations from hypotheses and static references from runtime behavior. Do not post vendor binaries, device serials or instance paths, credentials, decompiled source, or raw captures. Use synthetic fixtures and sanitized summaries instead. Do not collect evidence by flashing firmware, guessing writes, or running powered motor tests.

The initial implementation used AI assistance. Contributors should disclose substantive AI assistance in their change description and review and test the resulting work.
