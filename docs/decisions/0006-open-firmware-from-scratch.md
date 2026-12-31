# Decision 0006 — Our own open-source firmware, for every chip that benefits

Date: 2026-12-30 · Status: accepted (owner's statement)

## Context

The first firmware work patched the stock program. The owner wants more: "Like, fully
customized, open source firmware", and is "fine having firmware designed for everything
including the motor controller if it needs it and we could use enhancements".

## Decision

- The goal is firmware written from scratch, MIT licensed like the rest of the project, in
  `openfw/`. Patches to stock stay useful as experiments, not as the product.
- Every chip is in scope for design, the motor controller included, where a replacement
  brings a real improvement.
- Stock programs are a source of hardware facts only: pins, timings, message formats. No
  vendor code, data tables or decompiled source goes into `openfw/`.

## Consequences

- [The plan](../open-firmware-plan.md) sets the order. The panel comes first, the motor last.
- **No safety rule changes.** Nothing is flashed without proven recovery on spare hardware and
  the owner's approval for that step. Motor code stays in simulation until the hard safety
  gate in [safety](../safety.md) is met. The patch and update tools still refuse the motor chip.
- This narrows decision 0005's "custom firmware" to firmware of our own.
