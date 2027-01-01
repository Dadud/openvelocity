<div align="center">

# OpenVelocity

**Open firmware and a companion app for the Turtle Beach VelocityOne Race**

[![Join Dadud's Den of Slop on Discord](https://img.shields.io/badge/Discord-Dadud's_Den_of_Slop-5865F2?logo=discord&logoColor=white)](https://discord.gg/HzmYvY5Q6f)
[![Tests](https://github.com/Dadud/openvelocity/actions/workflows/ci.yml/badge.svg)](https://github.com/Dadud/openvelocity/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

### 💬 [Join Dadud's Den of Slop on Discord](https://discord.gg/HzmYvY5Q6f)

[What works](#what-works-today) · [Try it](#try-it) · [Questions](#questions) · [Documentation](docs/README.md) · [Help out](#help-out)

<img src="docs/images/screen-dash.png" width="640" alt="Our screen design: strength, profile, rotation, steering arc, pedal bars and shift lights">

<sub>Our own design for the wheel's screen, drawn by a simulator. It has not been on a real screen yet.</sub>

</div>

OpenVelocity is writing new firmware from scratch for the VelocityOne Race, the PC/Xbox model, and an app to go with it.
The goal is a wheel you can set up your way, with a tested way back to the original firmware.

> [!WARNING]
> **There is nothing to install yet.** This is work in progress on a wheel with a strong motor. Early test builds have
> run on one wheel, the owner's. Installing could permanently break yours, and nobody has repaired a broken one.

This is an independent project. It is not made, approved or supported by Turtle Beach.

## What works today

| Part | State |
|---|---|
| **Main program** (USB, menus, force feedback, settings) | Works in simulation. An early version started on a real wheel but had no USB connection. That is fixed in simulation and not yet tried on the wheel |
| **Control panel, radio, rim and pedals programs** | Written; each matches the original in simulation |
| **Motor program** | Being written, for simulation only. It needs a [safety review](docs/safety.md) before it may drive a real motor |
| **Virtual wheel** | Runs our programs and the original ones, so they can be compared. [How close it is to the real thing](docs/simulation/fidelity.md) |
| **Companion app** | Shows a real wheel's versions, steering, pedals and buttons on Windows. Changes settings on a simulated wheel only |
| **Back to the original firmware** | Worked on the owner's wheel, also with our firmware on it. Never tried on a wheel that doesn't start |
| **New screen design** | Drawn. Not written to a real screen yet |

Nothing more is installed on a wheel until every chip has a program of ours ([why](docs/decisions/0014-every-chip-ours.md)).
See [each chip](docs/every-chip.md), the [full status](docs/STATUS.md) and the [roadmap](ROADMAP.md).

<details>
<summary><b>See all the screen pages</b></summary>

<img src="docs/images/screen-pages.png" width="856" alt="The dash and seven settings pages: strength, center spring, damping, smoothing, rotation, profile and brightness">

</details>

## Try it

You need [Python](https://www.python.org/downloads/) 3.10 or newer. These steps don't need a wheel, and they never send anything to one.

```sh
git clone https://github.com/Dadud/openvelocity.git
cd openvelocity
python -m pip install -e .
python -m openvelocity companion --simulate
```

Open the address it prints and choose **Open-firmware settings** to change settings on a simulated wheel.

With a VelocityOne Race plugged in, these only listen:

```sh
python -m openvelocity info       # versions the wheel reports
python -m openvelocity doctor     # health check
python -m openvelocity monitor    # live steering, pedals and buttons; Ctrl+C stops
```

They are tested on a real wheel on Windows. Linux needs [one extra step](docs/using-the-tools.md#linux) and has not met a real wheel yet.
The [tools guide](docs/using-the-tools.md) also covers the virtual wheel, dash previews and the research tools.

## Questions

**Can I install it on my wheel?** Not yet. There is no release, and the steps in this repository are for the owner's own wheel.

**Will it work on Xbox or PlayStation?** No. Consoles only accept wheels that pass an authentication check, and we don't bypass it. Putting the original firmware back brings Xbox back.

**Does it support the PS5 model or the KD3?** No, only the PC/Xbox VelocityOne Race.

**Does it make the wheel stronger?** No. The original power limits and protections stay.

**Is there any Turtle Beach code in here?** No. We write everything ourselves from what the original does, and no original firmware is shared here.

## Help out

- **Say hello or ask something** in [Dadud's Den of Slop](https://discord.gg/HzmYvY5Q6f).
- **Found a mistake?** Open an [issue](https://github.com/Dadud/openvelocity/issues). Report anything that could make a wheel unsafe [privately](SECURITY.md).
- **Want to write code?** Start with [CONTRIBUTING](CONTRIBUTING.md) and the [backlog](docs/backlog.md). Most of the work needs no wheel. Coding agents also follow [AGENTS.md](AGENTS.md).

Never post firmware files, serial numbers or USB recordings. A recording can hold what you typed on your keyboard.

[MIT license](LICENSE), for our own work only · [Changelog](CHANGELOG.md) · [Credits and prior art](docs/related-work.md)
