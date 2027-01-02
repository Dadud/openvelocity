<div align="center">

# OpenVelocity

**Open firmware and a companion app for the Turtle Beach VelocityOne Race**

[![Join Dadud's Den of Slop on Discord](https://img.shields.io/badge/Discord-Dadud's_Den_of_Slop-5865F2?logo=discord&logoColor=white)](https://discord.gg/HzmYvY5Q6f)
[![Tests](https://github.com/Dadud/openvelocity/actions/workflows/ci.yml/badge.svg)](https://github.com/Dadud/openvelocity/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

### 💬 [Join Dadud's Den of Slop on Discord](https://discord.gg/HzmYvY5Q6f)

[On the real wheel](#proven-on-a-real-wheel) · [What works](#what-works-today) · [Try it](#try-it) · [Questions](#questions) · [Documentation](docs/README.md) · [Help out](#help-out)

<img src="docs/images/screen-dash.png" width="640" alt="Our screen design: strength, profile, rotation, steering arc, pedal bars and shift lights">

<sub>Our own design for the wheel's screen, drawn by a simulator. It can be written from the app now, but has not been on a real screen yet.</sub>

</div>

OpenVelocity is writing new firmware from scratch for the VelocityOne Race, the PC/Xbox model, and an app to go with it.
The goal is a wheel you can set up your way, with a tested way back to the original firmware.

**🏁 It boots.** On January 1, 2027 our own main program started on a real VelocityOne Race for the first time.

> [!WARNING]
> **There is nothing to install yet.** This is work in progress on a wheel with a strong motor, tested on one wheel
> only. Installing could permanently break yours, and nobody has repaired a broken one.

This is an independent project. It is not made, approved or supported by Turtle Beach.

## Proven on a real wheel

All of this happened on the owner's own wheel. Everything else on this page is tested in simulation only.

| | What | Result |
|---|---|---|
| ✅ | **Our main program boots** (0.1.0) | The dash says OPEN, the wheel turns smoothly, and the steering dot follows it |
| ✅ | **Our own installer works** | It wrote the original firmware, a changed copy of it, and our program. Each took one try |
| ✅ | **The wheel takes a changed program** | With one number changed, the dash said V9.92 and everything else still worked |
| ✅ | **There is a way back** | With our program installed, holding View while plugging in USB opened update mode, and the original went back on |
| ✅ | **The app reads the wheel** | Steering, pedals, paddles and most buttons, live on Windows |
| ✅ | **Windows sees the wheel with our program** (0.1.3) | The app names it and reads its settings. 0.1.0 had no USB; the fix works |
| ✅ | **The wheel's buttons, with our program** | They reach Windows. Steering, pedals and force are being tested |
| ✅ | **Installing from the app** | The owner put 0.1.3 on with the app's Firmware page |
| ⬜ | **Controls, settings changes, menus, force feedback and the new screen design with our program** | Not reported from the wheel yet |

The wheel is back on the original firmware for now. The details are in the [evidence register](docs/evidence.tsv), EV-324 to EV-349, EV-378 and EV-379.

## What works today

| Part | State |
|---|---|
| **Main program** (USB, menus, force feedback, settings) | **Runs on a real wheel, and Windows sees it.** Force feedback was felt in BeamNG.drive, but very weak. Since 0.1.4 two differences from the original are fixed ([EV-388, EV-389](docs/evidence.tsv)), and games see the original's USB number and use its default setup. 0.1.5 can pass on a game's force in proportion, which the original doesn't (EV-392). It hasn't been on the wheel yet. Menus work in simulation |
| **Control panel, radio, rim and pedals programs** | Written; each matches the original in simulation |
| **Motor program** | Written, and gives the original's force in simulation. It needs a [safety review](docs/safety.md) before it may drive a real motor |
| **All six together** | The simulated wheel runs on our programs alone: it starts, finds its center, and a computer sees the rim, the pedals and the panel, and can push the wheel |
| **Virtual wheel** | Runs our programs and the original ones, so they can be compared. [How close it is to the real thing](docs/simulation/fidelity.md) |
| **Control panel and radio programs from the app** | The tool installs them with the main program in one go and puts the originals back on the simulated wheel, also after a power cut halfway. The real wheel refused the radio twice when started from our program, before anything was written, so it now starts from the original (EV-397) |
| **Pedals program from the app** | The tool installs it and puts the original back on simulated pedals that run the maker's own loader |
| **Companion app** | A Windows program with its own window, tried on the owner's PC. Shows a real wheel's versions, steering, pedals and buttons on Windows. Has pages to change our firmware's settings and to install or remove it. Installing and reading settings worked on the real wheel; changing them there isn't reported yet |
| **Back to the original firmware** | **Worked on a real wheel**, also with our firmware on it. Never tried on a wheel that doesn't start |
| **New screen design** | Drawn, and the app can write it. Tested in simulation only, not on a real screen yet |

The first public release waits until every chip has a program of ours ([why](docs/decisions/0014-every-chip-ours.md)). Until then the owner tests on their own wheel.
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

Open the address it prints and choose **Settings** to change settings on a simulated wheel.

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

[MIT license](LICENSE). It covers our own code and documents only, not Turtle Beach's firmware, Tuner or other material, none of which is shared here · [Changelog](CHANGELOG.md) · [Credits and prior art](docs/related-work.md)
