# OpenVelocity

Independent open firmware and a companion app for the original Turtle Beach VelocityOne Race (PC/Xbox model). Not affiliated with Turtle Beach.

**Nothing here can change your wheel yet.** With a real wheel the tools only listen. Our own firmware for the main and panel chips runs in simulation and has never run on a wheel, and there is no installer for real hardware.

## Get started

```sh
python -m pip install -e .
python -m openvelocity capture replay fixtures/synthetic-race-input.jsonl
python -m openvelocity --help
```

The replay example needs neither a wheel nor a firmware archive. It classifies synthetic input reports and does not transmit anything. `devices`, `info`, `doctor` and `monitor` run on Windows and Linux. They are tested on a real wheel on Windows only; the Linux path has passed automated tests but has not met a wheel yet. Console compatibility is not claimed.

## With a wheel connected

```sh
python -m openvelocity info       # versions the wheel reports
python -m openvelocity doctor     # health check
python -m openvelocity monitor    # live steering, pedals and buttons; Ctrl+C stops
```

These only listen to what the wheel sends. The wheel reports a control only when it moves, so `monitor` stays quiet until you touch something. It also names profile and setting changes you make on the wheel. Steering, pedals, paddles and most buttons are confirmed on a real wheel; the [report layouts](docs/protocol/tuner-report-layouts.md#confirmed-on-hardware) list which. Put `--json` before the command for machine-readable output.

On Linux, reading the wheel needs permission for its `hidraw` device. Create `/etc/udev/rules.d/70-openvelocity.rules` with this line, then replug the wheel:

```
KERNEL=="hidraw*", ATTRS{idVendor}=="10f5", ATTRS{idProduct}=="7077", TAG+="uaccess"
```

## Run our firmware on a virtual wheel

Needs `arm-none-eabi-gcc` (Ubuntu: `gcc-arm-none-eabi`).

```sh
python openfw/build.py generated/openfw
python -m openvelocity.vwheel generated/openfw --out generated/vwheel.json
```

Both programs run together with simulated serial lines, flash, USB, motor and power supply. [What it can and can't tell](docs/simulation/fidelity.md).

## Preview a dash skin

```sh
python -m pip install -e '.[dashboard]'
python -m openvelocity dash preview /path/to/skin --page 0 --out page.png
```

The folder needs one `14*.bin` show file, one `22*.bin` initialization file and the numbered `.icl` icon libraries. The image is an approximation: it uses a stand-in font, initial values and no animation. Nothing is sent to the wheel.

## Optional local inputs

Set `OPENVELOCITY_ARCHIVE` or pass `--archive /path/to/local/archive` **before** the subcommand. The verifier expects `MANIFEST.txt` and a `firmware/` directory. Use only locally authorized files; no firmware or app assemblies ship with this project.

```sh
python -m openvelocity --archive /path/to/archive manifest verify
python -m openvelocity inspect /path/to/legal-local-image.bin
python -m pip install -e '.[dotnet]'
python -m openvelocity netmeta /path/to/local-assembly.dll --xref
```

`netmeta` reports static references, not runtime behavior. For a development checkout, install `'.[dev]'` and run `python -m pytest`.

## Display resource tools

The RMD display (DWIN DGUS) tools work on locally supplied show, initialization and icon-library files. Apart from `dash preview`, they aren't in the `openvelocity` command yet; run them as modules, each with `--help`:

```sh
python -m openvelocity.dgus_catalog --help    # catalog the show and initialization files
python -m openvelocity.dgus_pages --help      # per-page widget inventory
python -m openvelocity.dgus_icl --help        # icon library records, optional JPEG export
python -m openvelocity.dgus_bindings --help   # check icon references against libraries
python -m openvelocity.tuner_assets --help    # extract RMD resources from a local Tuner assembly
```

`src/openvelocity/dashboard.py` authors show, initialization and icon-library packages from scratch, and `tools/dashboard/build_demo.py` builds a demo package. Authored packages are checked only by this project's parsers; nothing is sent to a device, and whether the panel accepts them is unverified.

## Contributing

Several people and agents can work on OpenVelocity at once. [CONTRIBUTING](CONTRIBUTING.md) covers setup, claiming work, branches, evidence IDs and pull requests; agents should also follow [AGENTS.md](AGENTS.md). The [code map](docs/code-map.md) shows where each area lives.

## Project documentation

- [Which document holds what](docs/README.md), [roadmap](ROADMAP.md), [backlog](docs/backlog.md), and [the wheel's chips and links](docs/architecture.md)
- [Project status](docs/STATUS.md), [checkpoint history](docs/checkpoints/README.md), [code map](docs/code-map.md), [hardware matrix](docs/hardware-matrix.md), and [evidence register](docs/evidence.tsv)
- [Firmware archive map](docs/firmware-map.md), [native wheel and RMD analysis](docs/wheel-ui-analysis.md), and [capture plan](docs/protocol/capture-plan.md)
- [Safety](docs/safety.md), [security and safety reports](SECURITY.md), [recovery boundaries](docs/recovery.md), and [contributing](CONTRIBUTING.md)
- [Changelog](CHANGELOG.md) · [MIT license](LICENSE) · [Credits, prior art and licences](docs/related-work.md#licences-and-attribution-how-we-use-what-we-learn)

No hardware writes, firmware flashing, calibration, force-feedback output, or motor tests are supported. Vendor binaries, captures, and device identifiers stay local.
