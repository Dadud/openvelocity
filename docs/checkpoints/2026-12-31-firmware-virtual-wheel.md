# 2026-12-31: firmware, virtual wheel and project clean-up

- **Branch:** `claude/project-thread-fp5up5`
- **Author:** claude-agent

Offline work only. Nothing was sent to a wheel, and our firmware didn't change.

## Findings

- EV-201 to EV-205. In short: the interpreter holds up, both programs have time to spare, a hang can hold force for
  1.6 s or more, noise can change a force, and the supply can't be judged with guessed numbers.
- [Thirteen contradictions](../audit/2026-12-31-contradictions.md) between documents, code and evidence.

## Changed

- `src/openvelocity/vwheel/`: both programs on one clock, with strict chips, timed links, USB, motor and supply.
- `thumb_sim` refuses instructions it used to mistake for others.
- One home per fact ([docs/README](../README.md)), one [backlog](../backlog.md), an
  [assumption register](../assumptions.md), [superseded beliefs](../superseded.md) and a
  [fidelity page](../simulation/fidelity.md). AGENTS, CONTRIBUTING, README, ROADMAP, STATUS and recovery rewritten or corrected.

## Verified

- Physics against formulas, an energy balance and finer steps. Chip rules one by one. 14 scenarios.
- Not run here: tests that need the private archive.

## Open

- Stock programs on the virtual wheel, and the missing loader code (B-01, B-02).
