# Passive capture runbook (owner-run)

Goal: record what the stock Tuner sends and receives while it **only reads** from the
wheel, so settings, presets and dash work (roadmap v0.3 and v0.4) can start from evidence.
This has not produced a real trace yet. It is owner-run only: agents and contributors
prepare the tools, the owner records.

Never apply settings, start an update, restore, calibrate, or run a force-feedback test to
collect evidence.

## Before you start (once)

1. Confirm the wheel enumerates as the original PC/Xbox Race: `python -m openvelocity devices`
   should list `10F5:7077`.
2. Use USBPcap, which ships with Wireshark on Windows. On the development machine its
   filter was installed but not active, which needs **one reboot**. Reboot when it suits
   you; nothing in this project restarts hubs or reboots for you.
3. Close other USB-heavy apps. A hub capture can include other devices on the same
   controller; the converter keeps only the wheel.

## Record (about 10 minutes)

1. Open Wireshark as administrator and pick the `USBPcap` interface the wheel is on (try
   each `USBPcapN`; the wheel's traffic shows within seconds of moving the steering).
   In that interface's options, turn on **Inject already connected devices descriptors
   into capture data**, so the converter can find the wheel by its descriptor.
2. Record three short sessions, saving each as pcapng under `captures/` in the repo
   (that folder is gitignored):
   - `captures/01-idle-no-tuner.pcapng`: Tuner closed, wheel idle, 30 seconds.
   - `captures/02-tuner-open.pcapng`: start capturing, open the Tuner, leave it on its first
     page for 30 seconds, stop.
   - `captures/03-device-info.pcapng`: start capturing, open the Tuner's device or firmware
     information view, wait 10 seconds, go back, stop.
3. While the Tuner is open, write down every version it shows (base, rim, pedals,
   shifter, display). This alone tests whether the idle `0x67` heartbeat carries version
   numbers (EV-066).

Do not open update, restore, calibration or force-feedback test screens.

## Convert and check (2 minutes)

```sh
python -m openvelocity.usb_capture captures/02-tuner-open.pcapng captures/02-tuner-open.jsonl
python -m openvelocity capture decode captures/02-tuner-open.jsonl
```

The converter prints a summary: which device it kept, frames per endpoint and direction,
report-ID histogram (a hypothesis), and what it skipped. If it can't tell which device is
the wheel it says so and lists the devices; pass `--device N`.

## Hand back

- Add the converter summaries and the Tuner's version list to a checkpoint file. They
  hold no serials or instance paths, and they become public once merged.
- Keep raw `.pcapng` files local. Share a converted `.jsonl` privately only after reading
  it; it can still hold device data the stock Tuner exchanged.
- Each new protocol observation gets an evidence row with the capture's SHA-256 and frame
  numbers.

## Alternatives

- **Windows USB ETW** avoids the reboot but needs elevation, and payload collection and
  converting `.etl` files are unverified here. See [no-reboot evidence](windows-no-reboot.md).
- **Linux usbmon** (Wireshark on `usbmonN`) produces pcap or pcapng the same converter
  reads. A contributor with a Race on Linux can capture enumeration and standard HID
  traffic this way. Whether the Tuner works in a Windows VM with USB passthrough is
  untested.

## Limits

The cached Windows HID map establishes report IDs and usage pages, not their meaning in a
Tuner exchange. The converter keeps interrupt transfers and HID class `SET_REPORT` /
`GET_REPORT` requests; it doesn't interpret their contents. Replay still covers input
frames only and can't reproduce Tuner requests.
