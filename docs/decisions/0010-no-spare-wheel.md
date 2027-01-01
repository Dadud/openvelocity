# Decision 0010: no spare wheel; a read-only backup comes first

Date: 2026-12-31 · Status: accepted (owner's statement)

## Context

Our plans asked for a second wheel, to prove recovery before the owner's only wheel is flashed. The owner
won't buy one: "I want to get as much info off the device cause I ain't buying another wheel and I want
this flash to go as perfectly as possible."

## Decision

- The spare wheel is no longer a condition for v1. A read-only backup of the owner's wheel takes its place, as far as
  the chips allow ([backup plan](../backup-plan.md)).
- The backup is read-only from start to end: no flashing, no update mode, no writes, no unlocking of a chip.

**Added 2026-12-31:** the owner also chose not to get the debug probe the chip read-outs need. The backup is on hold, so a first flash
would happen with neither a spare nor a backup. Whether to accept that is still open and the owner's to decide.

## What this does not change

- [Safety](../safety.md) stands, including its rule against trying things first on the main wheel. A first flash would break
  that rule, so it needs the owner to lift it for that one step, after seeing what the backup did and didn't get.
- Our own motor firmware stays in simulation.

## What it costs

With a spare, a failed first flash costs a spare. Without one it can cost the only wheel, **even with a backup**:

- A backup helps only if the chip can also be written through its pads. We can't try that beforehand, because trying it is a write.
- A chip may be locked. Then it has no backup, and the missing part of the base loader stays missing.
- The first real test of recovery will be on the wheel it is meant to save.
- Opening the wheel and soldering to it has its own risk of damage, and probably ends any warranty.

Older pages that say "spare wheel" or "spare hardware" keep their reason: the check is still untried. Where they make
it a condition for v1, this decision replaces them.
