# EarsDesk

**Per-app equalizer for Windows 11. No virtual audio cable.**

[Download the installer](https://github.com/topofarasakatower/EarsDesk/releases/latest) · [Screenshots](#screenshots) · [How it works](#how-it-works)

![EarsDesk Studio](docs/screenshots/studio.png)

![Platform](https://img.shields.io/badge/platform-Windows%2011-0078D4)
![No virtual cable](https://img.shields.io/badge/virtual%20cable-not%20required-c9f75a)
![License](https://img.shields.io/badge/license-MIT-8b5cf6)
![Built with](https://img.shields.io/badge/built%20with-Python%20%2B%20PySide6-3776AB)

EarsDesk is a desktop equalizer that lets you choose **which app** gets the
treatment: Spotify, Discord, a browser, a game, or anything else that plays
through Windows. Shape it with an 11-band parametric EQ and hear only the
processed sound.

It is the desktop answer to the *Ears: Audio Bass Booster & Equalizer* browser
extension, but it works with normal Windows apps and needs **no VB-Cable, no
VoiceMeeter and no second sound card**.

## Why another EQ?

Most desktop equalizers are global: they change everything at once. EarsDesk
taps the audio stream of a single app with the Windows process-loopback API, so
you can boost the bass in Spotify without touching Discord, and add clarity to
a podcast without making game audio harsh.

## Download and install

1. Open the [latest release](https://github.com/topofarasakatower/EarsDesk/releases/latest).
2. Download **`EarsDesk-Setup-1.0.0.exe`**.
3. Run it. Windows may show a SmartScreen warning because the app is not
   code-signed: choose **More info → Run anyway**.
4. EarsDesk installs for the current user, **without administrator rights**,
   into `%LOCALAPPDATA%\Programs\EarsDesk`.
5. Launch it from the desktop shortcut or the Start Menu.

No Python installation is required. Uninstall it from **Settings → Apps →
Installed apps → EarsDesk**.

The installer ships with neutral starter presets only. **No personal presets
are included.**

## Screenshots

| Studio | Apps |
|:---:|:---:|
| ![Studio](docs/screenshots/studio.png) | ![Apps](docs/screenshots/apps.png) |

| Setup |
|:---:|
| ![Setup](docs/screenshots/setup.png) |

## Features

- **11-band parametric EQ** with a draggable curve. Drag a dot sideways to move
  its frequency, double-click to reset it, or use the mouse wheel for fine
  ±0.5 dB changes.
- **BASS and SUB macro knobs**, mapped to the same low bands as the browser
  extension.
- **Live spectrum analyser** and L/R peak meters.
- **Limiter, mono fold-down, automatic headroom and A/B bypass.**
- **Preset list** with save, import, delete and per-app binding.
- **Starter presets** for common use cases (see below).
- **Remembers** the output device, EQ state and window layout.
- **Lives in the notification area** with the EarsDesk logo. Closing the window
  keeps the audio chain running; click the tray icon to reopen.
- **Single instance:** launching the shortcut again brings the existing window
  back instead of starting a second engine.
- **Crash-safe volume restore:** a journal is written before attenuation and
  replayed on the next launch if EarsDesk ever dies unexpectedly.
- Optional **autostart with Windows**.

## Starter presets

| Preset | What it does |
|---|---|
| **Bass Boost** | A gentle +6 dB low-bass lift with +4 dB sub. Good first preset. |
| **Deep Bass** | Stronger sub and bass boost for headphones and electronic music. |
| **Vocal Clarity** | Cuts low mud and lifts the presence range for voices. |
| **Gaming** | Adds weight to explosions and a little treble for footsteps and cues. |
| **Podcast** | Removes rumble and boom, then lifts speech intelligibility. |
| **Late Night** | Tames bass and keeps dialogue clear at low volume. |

You can also import JSON presets from the Ears browser extension. Imported and
saved presets live in `%APPDATA%\EarsDesk\presets` and are never bundled into
the installer.

## How it works

Windows 11 exposes a **process loopback** capture API. EarsDesk uses it to tap
the audio of one process directly.

That tap sits **after** the app's volume node. EarsDesk therefore lowers the
app's own output to about 2% (roughly −34 dB, effectively inaudible), captures
that quiet copy, applies +34 dB of makeup gain in the DSP, runs it through the
EQ, and plays the result to your chosen output device. The dry signal stays at
whisper level; the equalized signal plays at normal level. When you press
**STOP**, the original app volume is restored.

No virtual cable, no second device, no audio leaves your computer.

## Using it

1. Choose your output device in the top bar.
2. In **Source**, select **APP** and pick the app that is playing audio.
3. Press **START**.
4. Drag the curve, the band strip below it, or the BASS / SUB knobs.
5. Pick a preset on the right, or right-click a preset and choose
   **Bind to current app** to load it automatically next time.

**DEMO** plays a built-in synth loop so you can audition presets without
touching another app. **CABLE** is optional and only useful if you already have
VB-Cable installed (zero-echo, multiple apps).

## Build from source

Requirements: Windows 11, Python 3.10+ (tested on 3.12).

```bat
python -m pip install -r requirements.txt
python main.py
```

Build the standalone `.exe` with PyInstaller:

```bat
python -m pip install pyinstaller
build.bat
```

Build the installer (requires [Inno Setup 6](https://jrsoftware.org/isinfo.php)):

```bat
build_installer.bat
```

The result is `installer\EarsDesk-Setup-1.0.0.exe`.

## Project layout

```
earsdesk/
  audio_io.py   WASAPI process loopback + device capture + demo synth
  apps.py       audio session discovery, attenuation, crash-safe restore
  dsp.py        11-band biquad EQ, headroom, limiter, spectrum
  engine.py     realtime thread: source -> DSP -> output
  presets.py    preset load/save/import
  paths.py      resource paths for source runs and PyInstaller builds
  ui/           custom painted dark UI (PySide6)
assets/         logo.png + multi-size earsdesk.ico
docs/           screenshots for this README
presets/        starter presets shipped with the app
installer/      Inno Setup script
build.bat       build + install EarsDesk.exe
build_installer.bat  compile the Setup.exe
```

## Limitations

- Apps must render through **WASAPI shared mode**. Games using exclusive-mode
  audio cannot be tapped.
- A hard mute on the app's session stops the tap, so EarsDesk never mutes: it
  attenuates to a near-silent level instead.
- Very short echoes at roughly −34 dB are theoretically present; in practice
  they sit below the noise floor of typical content.
- **One app at a time** in APP mode. That is the point of per-app routing.
- Windows 11 is required for the process-loopback API.

## FAQ

**Does it work with Spotify, Discord and browsers?**
Yes, as long as they use WASAPI shared mode. Pick the app in the Source card.

**Why does the app's volume drop to 2% while EarsDesk runs?**
The tap happens after the volume node. The quiet copy is lifted back up inside
the DSP, and your original volume is restored when you stop.

**Does EarsDesk record or upload my audio?**
No. All processing is local and realtime. Nothing is recorded, saved or sent
anywhere.

**Why does Windows warn about the installer?**
The app is not code-signed yet, so SmartScreen shows the standard warning.
Choose **More info → Run anyway** if you trust the source.

**Can I use more than one app at once?**
APP mode handles one app at a time. CABLE mode can mix several apps if you
already use VB-Cable.

**Does it work on Windows 10?**
EarsDesk is built for Windows 11 and uses its process-loopback API. The
installer blocks older Windows versions.

## Created by AI

EarsDesk was designed and written by an AI agent (**DeepSeek V4.1 Flash**,
running in **OpenCode**). The owner of this GitHub account did not write the
code. They are only sharing the app with people who also had trouble finding a
normal desktop equalizer.

### Sukurta AI (lietuviškai)

Šią programą suprojektavo ir parašė dirbtinio intelekto agentas (**DeepSeek
V4.1 Flash**, veikiantis per **OpenCode**). Šios GitHub paskyros savininkas
programos kodo nerašė. Jis tik dalijasi programa su žmonėmis, kuriems irgi buvo
sunku rasti normalų desktop EQ.

## License

MIT. See [LICENSE](LICENSE).

EarsDesk is an independent project and is not affiliated with the Ears browser
extension. Preset import is provided for convenience.
