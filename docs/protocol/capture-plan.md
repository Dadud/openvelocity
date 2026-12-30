# Passive capture plan

The goal is to compare idle traffic against ordinary **device-information navigation** in the stock Tuner. This workflow has not yet produced a real trace. Do not apply settings, start an update, calibrate, or run a force-feedback test to collect evidence.

1. Confirm the original PC/Xbox Race is enumerated as `10F5:7077` with `python -m openvelocity devices`.
2. Choose a capture backend. [Windows USB ETW](windows-no-reboot.md) avoids installing a driver or rebooting, but requires elevation; payload collection has not been verified. USBPcap is an alternative if already active. On the development machine its filter was installed but not active without a reboot. Do not restart hubs or reboot without separate approval.
3. After owner approval, collect a short idle baseline, then a second short session with the owner opening the ordinary device-information view. Stop promptly. Do not open update, restore, or calibration functions.
4. Keep raw traces in ignored `captures/`. Capture tools may record other devices on the same controller. Identify the target device and filter out unrelated data before extracting a sanitized summary. Do not publish raw traces or device instance paths.
5. Record backend, device match, direction, observed report lengths, and timing. Converting a native USB capture to the project JSONL format is not yet implemented. The existing CLI can decode JSONL and replay its input-only subset offline; it cannot reproduce Tuner requests.

The cached Windows HID map establishes reported IDs and usage pages, not their meaning in a Tuner exchange. See [no-reboot evidence](windows-no-reboot.md) for the verified metadata and its limits.
