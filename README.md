# Netherworld

Netherworld is a Dark World-style dual channel reverb effect for standalone MPCs.

![Netherworld PEDAL page](docs/screenshots/netherworld.png)

The Dark channel has three programs: MOD (reverb through a worn tape), SHIM (looped slices with octaves) and BLACK
(a loud note freezes the sound). The World channel has HALL, PLATE and SPRING. You can put the channels in parallel
or in series, in each order. The plugin also has 16 dip switches, ramping, expression, two preset slots and a BENT
page with circuit bends.

Not affiliated with or endorsed by the makers of the original hardware.

The full manual is [docs/MANUAL.md](docs/MANUAL.md).

## Requirements

* MPC OS 3.10.1 or later.
* On the MPC, go to **Preferences > Enhancements (Beta)**. Turn on **Enable Enhancements** and
  **External Plugin Support**. Restart the MPC.

## Install

**With the OpenMPC Plugin Manager.** The [OpenMPC catalog](https://open-mpc.github.io/) lists Netherworld (id
`netherworld`) after its entry is merged.

1. Install the Plugin Manager on the MPC. Follow [Install the Plugin Manager](https://open-mpc.github.io/install.html).
2. Open the Plugin Manager. Select Netherworld.
3. Push **Apply**. The MPC restarts one time.

**By hand.**

1. Download `Netherworld-<version>-mpc-sdk.zip` from the [Releases](../../releases) page.
2. Unzip it.
3. Copy the folder `GreasyCratez - VST - Netherworld` into the folder `VST2 Plugins` at the root of an MPC drive.
4. Restart the MPC.
5. On a track, add an insert effect: **External VST Plugins > GreasyCratez > Netherworld**.

The same folder works on 32-bit and 64-bit MPCs. To remove the plugin, delete the folder.

## MPC Sample (Knob FX)

Netherworld is an effect, so it also runs on the MPC Sample as a Knob FX.

* Firmware 1.4.0 or later.
* Go to **MIDI Config > Dev Enhancements (Beta)** and turn on **Custom Plug-In Support**.
* Copy the plugin folder to the MPC Sample's microSD card in SD Card Access mode.

The MPC Sample has no screen for the plugin. These six knobs are its controls:

| | Knob 1 | Knob 2 | Knob 3 |
|---|---|---|---|
| Knobs | Mix | Dwell | Decay |
| Shift + knobs | Dark (Dark channel on above half) | Modify | Tone |

The World channel is on by default, so the MPC Sample starts with a hall reverb.

## Pages and Q-Links

**PEDAL** (the pedal face and the OUTBOARD panel). Each Q-Link bank is one column of the screen. Read each bank from
top to bottom.

| Bank 1 (Dark strip) | Bank 2 (centre strip) | Bank 3 (World strip) | Bank 4 (outboard) |
|---|---|---|---|
| Decay | Mix | Dwell | Ramp Time |
| Modify | Tone | Pre-Delay | Expression |
| Dark Prog | Routing | World Prog | Width |
| Dark On | Preset | World On | Level |

**DIPS** (the two dip switch banks). This page keeps rows of four, because the switches are a horizontal strip on the
pedal. Read each row from left to right.

| Row | Switch 1 | Switch 2 | Switch 3 | Switch 4 |
|---|---|---|---|---|
| Left bank 1-4 | Exp Mix | Exp Dwell | Exp Modify | Exp Tone |
| Left bank 5-8 | Exp PD | Bounce | MoTB D | MoTB W |
| Right bank 1-4 | Rise Mix | Rise Dwell | Rise Modify | Rise Tone |
| Right bank 5-8 | Rise PD | Buffer | Trails | Sweep |

**BENT** (circuit bends; no effect while Bend is off). This page uses rows of four. Read each row
from left to right.

| Row | Q-Link 1 | Q-Link 2 | Q-Link 3 | Q-Link 4 |
|---|---|---|---|---|
| Top | Alias | Bit Drop | Glitch | Starve |
| Bottom | Crosstalk | Howl | Chip | Bend |

Program mode Q-Links use the four PEDAL banks.

## Skin previews

| PEDAL | DIPS | BENT |
|---|---|---|
| ![PEDAL](docs/skin-preview/Netherworld%20-%20PEDAL%20(clean).png) | ![DIPS](docs/skin-preview/Netherworld%20-%20DIPS.png) | ![BENT](docs/skin-preview/Netherworld%20-%20BENT.png) |

## Tested on

From [tested.json](tested.json):

| Version | Device | MPC OS | Date |
|---|---|---|---|
| 0.1.1 | MPC Key 61 | 3.10.1.12 | 2026-12-05 |
| 0.1.2 | MPC Key 61 | 3.10.1.12 | 2026-12-06 |
| 0.1.3 | MPC Key 61 | 3.10.1.12 | 2026-12-06 |
| 0.1.4 | MPC Key 61 | 3.10.1.12 | 2026-12-12 |
| 0.1.5 | MPC Key 61 | 3.11.0.12 | 2026-12-20 |
| 0.2.0 | MPC Key 61 | 3.11.0.12 | 2026-12-22 |
| 0.2.1 | MPC Key 61 | 3.11.0.12 | 2026-12-28 |

The 0.1.5 files were tested on the MPC Key 61 (MPC OS 3.11.0.12) on 2026-12-20 while still numbered 0.1.4; only the version number changed after that test.

## Build from source

Clone [Akai's MPC Plugin SDK](https://github.com/inmusic-software/mpc-plugin-builder-sdk), then clone this repo into
`plugins/Netherworld`. Run `python tools/build_all.py` (Python with Pillow).

The release steps are in [docs/RELEASING.md](docs/RELEASING.md).

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez) and [mpcplug.com](https://mpcplug.com).
The plugins are free. [Leave a tip](https://ko-fi.com/greazy).

## Licence

MIT, Copyright (c) 2026 GreasyCratez ([LICENSE](LICENSE)).

* The plate reverb uses the tank that Jon Dattorro published in "Effect Design, Part 1: Reverberator and Other
  Filters", J. Audio Eng. Soc. 45(9), 1997. The code is a new implementation from the paper.
* The skin uses the fonts Barlow Semi Condensed, Montserrat and Sedgwick Ave (SIL Open Font License,
  [tools/fonts/](tools/fonts/)).
* All other DSP is original. The plugin shares no code with the original hardware.

## Changes

* **0.2.1** (2026-12-28): switching presets quickly is much lighter on the MPC. A pick no longer clears the long sound memories in one go, and only the knobs that changed are sent to the screen, once you stop on a preset. The sound, the parameters and the presets are the same. Tested on the MPC Key 61 (MPC OS 3.11.0.12).
* **0.2.0 (2026-12-22)** The PEDAL page in 3D: the brushed silver pedal and its near-black outboard panel on a wooden desk, a signal-path screen, bigger print, glass value windows. Sound, parameters, Q-Links unchanged.
* **0.1.5 (2026-12-20)** BENT page: the Greasy.wtf mark replaces the old crate logo. Sound, parameters, Q-Links unchanged.
* **0.1.4 (2026-12-12)** picking a preset in the MPC's PRESET menu now moves the knobs on the screen to the preset's values. Before, the sound changed but the knobs kept showing the old settings. Sound and parameters unchanged.
* **0.1.3 (2026-12-06)** Level-matched: switching it on no longer jumps in volume against the dry signal (Frozen Nave Level -6 dB, Spring Into Black -3 dB). Bent: Howler is exempt (built to howl).
* **0.1.2** Fix: in SHIM, a sound left running (most clearly at -1 oct with ~500 ms slices) could slowly build into
  loud feedback on the left channel. DC was piling up in the loop's regeneration; it is now blocked, and a safety
  governor backs the regeneration off if the loop ever runs near full scale. SHIM otherwise sounds as before.
* **0.1.1** The PEDAL page Q-Links are now four columns, one for each strip of the pedal.
* **0.1.0** First version.
