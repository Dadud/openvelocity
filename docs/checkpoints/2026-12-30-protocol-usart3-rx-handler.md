# Checkpoint — 2026-12-30 — USART3 RX handler and the 55-byte composite frame

Static continuation (option C).

## Implemented

- docs/protocol/usart3-rx-handler.md; EV-140 (RX handler + EV-134 correction),
  EV-141 (part 3 is not the USART3 peer).

## Verified

- Undecompiled USART3 RX handler 0x08019150 gates on len==0x37 and classifier;
  copies 0x2000a1ec -> 0x2000a22c; re-arms DMA.
- Normal USART3 frame = 55 bytes embedding VCU frame at +0x21.
- Part-3 whole-image BL scan: only one push caller (the frame builder).
- Classifier FUN_08018e94's sole caller is 0x080191e0 (EV-134 superseded).

## Open

- Aggregator device identity; the 82 05 77 acceptance path meaning.
