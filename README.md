# OpenVelocity

Independent, read-only research tools for the original Turtle Beach VelocityOne Race (PC/Xbox model). Not affiliated with Turtle Beach. This is an early developer preview, **not** a replacement tuner, firmware installer, or recovery utility.

## Get started

```sh
python -m pip install -e .
python -m openvelocity capture replay fixtures/synthetic-race-input.jsonl
python -m openvelocity --help
```

The replay example needs neither a wheel nor a firmware archive. It classifies synthetic input reports and does not transmit anything. `devices` and `info` use Windows PnP; only the offline toolkit is included in cross-platform CI. The project does not claim Linux hardware or console compatibility.

## Optional local inputs

Set `OPENVELOCITY_ARCHIVE` or pass `--archive /path/to/local/archive` **before** the subcommand. The verifier expects `MANIFEST.txt` and a `firmware/` directory. Use only locally authorized files; no firmware or app assemblies ship with this project.

```sh
python -m openvelocity --archive /path/to/archive manifest verify
python -m openvelocity inspect /path/to/legal-local-image.bin
python -m pip install -e '.[dotnet]'
python -m openvelocity netmeta /path/to/local-assembly.dll --xref
```

`netmeta` reports static references, not runtime behavior. For a development checkout, install `'.[dev]'` and run `python -m pytest`.

## Project documentation

- [Roadmap](ROADMAP.md) and [detailed milestone gates](docs/VelocityOne_Race_Roadmap.md)
- [Project status](docs/STATUS.md), [hardware matrix](docs/hardware-matrix.md), and [evidence register](docs/evidence.tsv)
- [Firmware archive map](docs/firmware-map.md), [native wheel and RMD analysis](docs/wheel-ui-analysis.md), and [capture plan](docs/protocol/capture-plan.md)
- [Safety](docs/safety.md), [recovery boundaries](docs/recovery.md), and [contributing](CONTRIBUTING.md)
- [Changelog](CHANGELOG.md) · [MIT license](LICENSE)

No hardware writes, firmware flashing, calibration, force-feedback output, or motor tests are supported. Vendor binaries, captures, and device identifiers stay local.
