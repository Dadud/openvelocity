# Decision 0011: a frozen game or position sensor is handled as in stock

Date: 2026-12-31 · Status: in use for v1, until the owner wants it otherwise

## Context

In simulation our main program keeps the last force when a game freezes, and carries on when the position freezes or jumps
(EV-218). Played on the same virtual wheel, stock's main program does the same (EV-233).

## Decision

- v1 does what stock does. A time limit on a quiet game could stop effects the game means to keep, and nobody asked for one.
- One difference stays, because it is safer: when the USB cable comes out, ours drops the force. Stock keeps it.

## What would change this

What stock's **motor** program does with a wrong position, once it runs in simulation.
