# Checkpoint — 2026-12-30 — USART2 bridge and $Z sub-parser

Continuation of W1. Static only.

## Implemented

- docs/protocol/usart2-bridge.md; EV-132.

## Verified

- USART2 TX queue (20 slots, push/pop helpers) and its heavy pushers.
- FUN_08012004 ($Z 0xA5 parser) is invoked from the USB dispatcher path and
  replies via the same USART2 queue -> USB-to-USART2 bridging.

## Open

- USART2 peer identity; USART1 peer identity.
