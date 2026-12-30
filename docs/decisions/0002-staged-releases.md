# Decision 0002 — Staged releases toward the owner's feature goals

Date: 2026-12-30 · Status: release order replaced by [decision 0005](0005-release-needs-firmware-and-app.md); originally accepted (owner asked for a simple first release that later
expands)

## Context

The research roadmap (`docs/VelocityOne_Race_Roadmap.md`) orders work by safety gates,
not by what a user gets. The owner's goal for the project is broader than the first
milestones it lists: presets, better force-feedback tuning, custom dash skins, automatic
game support, rim LED and RPM-gauge colors, clearer on-device settings navigation, and
eventually flashing the wheel from OpenVelocity itself. The owner wants the first real
release to be simple and the later ones to add those features.

Most of that list does not need custom firmware. Presets need the stock configuration
protocol. Game support, shift lights and RPM colors are host-side telemetry. Custom skins
plausibly use the stock display update path, which the Tuner drives over HID (EV-050).
Only on-device menus and motor behavior need replacement firmware.

## Decision

Cut releases by user-facing scope, in this order, and keep the research phases and gates
as the safety conditions each release must meet:

1. v0.1 read-only companion: device info, health check, live input monitor, offline skin
   preview. It needs no Tuner capture, so it is not blocked on Phase 1.
2. v0.2 game telemetry on the PC, BeamNG first.
3. v0.3 settings and presets (Gate 2).
4. v0.4 dash skins, telemetry and LEDs on the wheel (Gate 3).
5. v0.5 our own updater for stock images (Gate 4).
6. v1.x replacement firmware per component (Gate 5), motor control last (Gate 6).

`ROADMAP.md` holds the release table. The detailed roadmap keeps the phases and gates.

## Consequences

- The next priorities shift from "wait for a capture" to v0.1 work that can start now.
- A new `telemetry` area covers game telemetry readers and their schema.
- The earlier milestone list in the detailed roadmap (section 8) is superseded.
- No safety rule changes. Every write still needs the gates, an allowlist, and explicit
  owner approval.
