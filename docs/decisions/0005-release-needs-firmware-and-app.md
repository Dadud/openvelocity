# Decision 0005 — A release needs custom firmware and a companion app

Date: 2026-12-30 · Status: accepted (owner's statement)

## Context

Decision 0002 cut small releases, starting with a read-only companion and leaving custom
firmware to v1.x. The owner does not want that: "i didnt want any release unless it both
involved a custom firmware and a companion app".

## Decision

No further public release until one contains both a companion app and custom firmware for the
wheel. This replaces the release order in decision 0002. v0.0.1 stays as published unless the
owner says otherwise.

## Consequences

- Firmware groundwork comes first: update protocol, recovery, then a small custom change.
- The version stays a development version. A read-only companion is a milestone, not a release.
- No safety rule changes. Nothing is flashed without spare-hardware recovery and the owner's
  explicit approval.
