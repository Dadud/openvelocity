# Protocol checkpoint — USB capture converter and capture runbook

Date: 2026-12-30 · Branch: `protocol/usbpcap-converter` · Author: Claude (AI agent, for the owner)

- Added: `src/openvelocity/usb_capture.py` reads pcap and pcapng from USBPcap (link type
  249) and Linux usbmon (189, 220), finds the wheel by its 10F5:7077 device descriptor
  or `--device N`, and writes interrupt transfers plus HID class SET_REPORT/GET_REPORT
  requests as JSONL. Standard and vendor control requests are counted and skipped.
- Changed: the JSONL container accepts and validates `ep`, `xfer` and `setup`; summaries
  show frames per endpoint. Old files parse as before.
- Changed: `docs/protocol/capture-plan.md` is now a step-by-step owner runbook.
- Verified: synthetic pcapng (USBPcap) and pcap (usbmon) files built in the tests,
  including truncation; 105 tests pass on Python 3.10 and 3.13. Not yet run on a real
  capture.
- Open: the USBPcap control-transfer stage handling follows the documented header and is
  matched by IRP ID, but needs checking on the first real trace. No evidence rows added.
