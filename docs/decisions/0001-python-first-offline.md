# Decision 0001 — Python-first for Phase 0; Rust deferred to Phase 1 transport

Date: 2026-12-29 · Status: accepted

## Context

The launch prompt suggests Python for offline binary inspection and Rust for typed,
long-lived protocol tooling. Phase 0 is offline archive/image analysis plus a read-only
CLI; no hardware transport exists yet, and no captures are available.

## Decision

Implement Phase 0 entirely in Python 3 (stdlib-first) under `src/openvelocity/` with a
thin `tools/` script layer. Defer Rust crate scaffolding (`velocity-core`, etc.) to the
start of Phase 1 transport work, when the first real captures define the typed report
model.

## Consequences

- Faster iteration now; zero build toolchain requirements for archive verification.
- The CLI surface (`devices/info/doctor/manifest/capture/netmeta`) may be re-expressed in
  Rust later; Python modules stay as offline analysis tooling.
- `capture.py` defines the neutral container so the future Rust parser consumes the same
  fixtures (round-trip tests then become the porting gate).
- Deviation from the suggested layout (`crates/` first) is intentional and recorded here.
