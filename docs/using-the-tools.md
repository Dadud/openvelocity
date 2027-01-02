# Using the tools

Everything here runs on your computer. With a stock wheel plugged in, these tools **only listen**, unless you press a button on the app's Firmware page. Setup is in the
[README](../README.md#try-it).

## With a wheel connected

```sh
python -m openvelocity info       # versions the wheel reports
python -m openvelocity doctor     # health check
python -m openvelocity monitor    # live steering, pedals and buttons; Ctrl+C stops
python -m openvelocity companion  # the same in your browser
```

The wheel reports a control only when it moves, so `monitor` stays quiet until you touch something. It also names
profile and setting changes you make on the wheel. The [report layouts](protocol/tuner-report-layouts.md#confirmed-on-hardware)
list which controls are confirmed on a real wheel. Put `--json` before the command for machine-readable output.

### The app with our firmware

Windows only, and for now for the owner's wheel ([decision 0016](decisions/0016-test-release-and-the-app.md)). Start `OpenVelocity.exe` from the unpacked test release.
It is a program of its own, without a browser ([decision 0017](decisions/0017-a-windows-program.md)).

| Page | What it does |
|---|---|
| Live | Controls and versions, with stock and with ours. Finds the wheel again after it was unplugged or changed |
| Settings | Changes our firmware's settings on the wheel. With stock on it, the page says so and sends nothing |
| Firmware | Installs our main, panel, radio and pedals programs, or puts stock back. It warns first, and shows how far it is in the same window |

An update needs USBPcap and your own copy of the stock file. [The install guide](install-guide.md#steps-2-to-4-our-tool-go-for-each) says what to check afterwards.

### Linux

The Linux side passes automated tests but has not met a real wheel yet. Reading the wheel needs permission for its `hidraw`
device. Create `/etc/udev/rules.d/70-openvelocity.rules` with this line, then replug the wheel:

```
KERNEL=="hidraw*", ATTRS{idVendor}=="10f5", ATTRS{idProduct}=="7077", TAG+="uaccess"
```

## Without a wheel

```sh
python -m openvelocity companion --simulate   # change our firmware's settings on a simulated wheel
python -m openvelocity capture replay fixtures/synthetic-race-input.jsonl
```

The second one sorts made-up input reports, as an example of a recording.

## Our firmware on a virtual wheel

Needs `arm-none-eabi-gcc` (Ubuntu: `gcc-arm-none-eabi`).

```sh
python openfw/build.py generated/openfw
python -m openvelocity.vwheel generated/openfw --out generated/vwheel.json
```

The main and panel programs run together with simulated serial lines, flash, USB, motor and power supply.
[What it can and can't tell](simulation/fidelity.md). The [code map](code-map.md#running-modules-directly) has the
commands for the other chips and for the original programs.

## Preview a dash skin

```sh
python -m pip install -e '.[dashboard]'
python -m openvelocity dash preview /path/to/skin --page 0 --out page.png
```

The folder needs one `14*.bin` show file, one `22*.bin` initialization file and the numbered `.icl` icon libraries. The image
is an approximation: it uses a stand-in font, initial values and no animation. Nothing is sent to the wheel.

## Research tools

These read files you already have and are allowed to use. None ship with this project. Set `OPENVELOCITY_ARCHIVE` or
pass `--archive /path/to/local/archive` **before** the subcommand; the folder needs a `MANIFEST.txt` and a `firmware/` folder.

```sh
python -m openvelocity --archive /path/to/archive manifest verify
python -m openvelocity inspect /path/to/local-image.bin
python -m pip install -e '.[dotnet]'
python -m openvelocity netmeta /path/to/local-assembly.dll --xref   # static references, not what runs
```

The tools for the wheel's screen files run as modules, listed in the [code map](code-map.md#running-modules-directly).
`src/openvelocity/dashboard.py` writes such files from scratch, and `tools/dashboard/build_demo.py` builds a demo. Only our own
parsers have checked them, so whether the real screen accepts them is unknown.
