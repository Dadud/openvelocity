# Checkpoint — 2026-12-30 — CH58x radio UART protocol

Static continuation (aggregator hunt).

## Implemented

- docs/firmware/part1-radio.md updated; EV-142.

## Verified

- Part-1 UART TX only via two helpers into 0x40003008 / 0x40003808; frames are
  64 bytes starting 0x24 ($) + subtype (0x00/0x01/0x02/0x03/0x30/0x31).

## Open

- Does the radio talk to the ARM USART3 (gate length 55) or to another port;
  where the 55-byte composite with the VCU frame at +0x21 is built.
