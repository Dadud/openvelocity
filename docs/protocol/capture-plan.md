# Passive capture runbook (owner-run)

Goal: record what the stock Tuner exchanges with the wheel during ordinary viewing, so
settings, presets and dash work can start from evidence.
Normal use has not been recorded yet; a stock reinstall has (EV-340). It is owner-run only: agents and contributors
prepare the tools, the owner records.

**Opening the Tuner is not strictly read-only.** From its code, on every connect it asks
for state (`67 81 01`) and shift mode (`67 81 10`), and also sends `67 41 20 02`, a command
from its shifter-update code whose effect is unknown (EV-076). That is stock behavior each
time the Tuner opens, but run this only if you accept it.

Never apply settings, start an update, restore, calibrate, or run a force-feedback test to
collect evidence.

## Before you start (once)

1. Confirm the wheel enumerates as the original PC/Xbox Race: `python -m openvelocity devices`
   should list `10F5:7077`. **If it shows `10F5:7078`, stop and don't open the Tuner.** The
   Tuner treats that as boot mode, and its firmware page then starts an update without a
   click (EV-077).
2. Install USBPcap, then **reboot once** so its filter loads. Reboot when it suits you;
   nothing in this project restarts hubs or reboots for you. To check it afterwards, run
   `Get-CimInstance Win32_SystemDriver -Filter "Name='USBPcap'"` in PowerShell; `State`
   should be `Running`.
3. Wireshark is optional. USBPcap can be installed without it and has its own recorder,
   `USBPcapCMD.exe`, which the steps below use.
4. Close other USB-heavy apps. A hub capture can include other devices on the same
   controller; the converter keeps only the wheel.

## Record (about 10 minutes)

1. Open PowerShell **as administrator** in the repo folder and create `captures/` if it
   doesn't exist (it is gitignored).
2. Run `& "C:\Program Files\USBPcap\USBPcapCMD.exe"` with no options. It lists each
   `USBPcapN` hub and the devices on it. Note the number that has the wheel, then quit
   without recording.
3. For each session, start the recorder with that number. The prompt returns at once, because it runs in the background. Ctrl+C
   doesn't stop it; `Stop-Process -Name USBPcapCMD` does. The file can't be read until then. **It holds everything on that hub,
   typing included:** enter no passwords, and share it with nobody.

   ```powershell
   & "C:\Program Files\USBPcap\USBPcapCMD.exe" -d \\.\USBPcap1 -A --inject-descriptors -o captures\01-idle-no-tuner.pcap
   ```

   `--inject-descriptors` lets the converter find the wheel by its descriptor.
   With Wireshark instead, pick the same interface and turn on **Inject already connected
   devices descriptors into capture data**.
4. Record three short sessions:
   - `01-idle-no-tuner.pcap`: Tuner closed, wheel idle, 30 seconds.
   - `02-tuner-open.pcap`: start recording, open the Tuner, touch nothing for 30 seconds,
     stop.
   - `03-overview.pcap`: with the Tuner already open, start recording, open the Race
     **Overview** page, wait 10 seconds, stop.
5. Write down every version the Tuner shows on those pages. Expected from the idle
   heartbeat: base 1.92, display 1.20, pedals 1.04 (EV-073, EV-074).

Stay off these Tuner pages:

| Page | Why |
|---|---|
| Firmware | One click starts an update |
| Profiles | Selecting a slot sends a command to the wheel; saving writes a profile |
| System | Moving the brightness or timeout slider writes the profile; it also has reset and calibration |
| Shifter, pedals calibration | Mode and calibration commands |

## Convert and check (2 minutes)

```sh
python -m openvelocity.usb_capture captures/02-tuner-open.pcap captures/02-tuner-open.jsonl
python -m openvelocity capture decode captures/02-tuner-open.jsonl
```

The converter prints a summary: which device it kept, frames per endpoint and direction,
report-ID histogram (a hypothesis), and what it skipped. If it can't tell which device is
the wheel it says so and lists the devices; pass `--device N`.

In `02-tuner-open`, expect outgoing `67 81 01`, `67 81 10` and `67 41 20 02`, possibly padded
with zeros, then incoming `67 81 01` and `67 81 10`. In `03-overview`, expect outgoing
`67 81 e0 <slot> <page>` for pages 0 to 4 and matching replies. Anything different is worth
an evidence row. [Report layouts](tuner-report-layouts.md) explains the fields.

## Hand back

- Add the converter summaries and the Tuner's version list to a checkpoint file. They
  hold no serials or instance paths, and they become public once merged.
- Keep raw `.pcap` and `.pcapng` files local. Share a converted `.jsonl` privately only after reading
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
