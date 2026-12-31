<div align="center">

![CC-Gen-Ultimate Logo](ccgen/assets/icons/Square150x150Logo.scale-100.png)

# CC-Gen-Ultimate

**Free, open-source, fully offline studio for captions, subtitles, translation, transliteration, and dubbing - for any video or audio file, entirely on your machine.**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11%20%7C%20Linux-0078D4.svg)](#download--install)
[![Status](https://img.shields.io/badge/Status-Pre--release-orange.svg)](#roadmap)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB.svg?logo=python&logoColor=white)](pyproject.toml)

</div>

---

CC-Gen-Ultimate is a **free, open-source** desktop app that captions, translates, transliterates, and dubs your videos and audio, **entirely offline**. Drop a file, pick what you want, and correct the result beside a player. A dub can keep each original speaker's voice, use a voice you saved, or use a ready-made one, and the music and sound effects of the original stay. No account, no cloud upload, no subscription, no telemetry. Ever.

> *Your media. Your machine. Your subtitles.*

> **Status:** version 1.0.0 is the first release, for Windows and Linux (on GitHub Releases), with a [winget](#download--install) package to follow. See the [Roadmap](#roadmap) for what's next, including macOS and Android.

---

## Table of Contents

- [CC-Gen-Ultimate](#cc-gen-ultimate)
  - [Table of Contents](#table-of-contents)
  - [Who Is This For?](#who-is-this-for)
  - [Why CC-Gen-Ultimate?](#why-cc-gen-ultimate)
  - [Features](#features)
  - [Screenshots](#screenshots)
  - [Download \& Install](#download--install)
    - [Option 1 - Windows Package Manager (Coming Soon)](#option-1---windows-package-manager-coming-soon)
    - [Option 2 - Installers](#option-2---installers)
    - [Option 3 - Linux](#option-3---linux)
    - [Updating](#updating)
  - [Quick Start](#quick-start)
    - [Keyboard shortcuts](#keyboard-shortcuts)
  - [Profiles, Models, and Languages](#profiles-models-and-languages)
  - [Command Line](#command-line)
  - [Settings](#settings)
  - [Privacy \& Offline Guarantees](#privacy--offline-guarantees)
  - [Troubleshooting](#troubleshooting)
  - [Roadmap](#roadmap)
  - [For Developers](#for-developers)
  - [License \& Credits](#license--credits)
  - [Support the Project](#support-the-project)

---

## Who Is This For?

CC-Gen-Ultimate is for anyone who needs subtitles without handing their media over to a cloud service:

- **Content creators & YouTubers** who need accurate captions without a subscription to a captioning SaaS
- **Journalists & researchers** transcribing interviews that can't leave their machine for confidentiality reasons
- **Language learners** who want to see foreign-language audio transcribed, translated, and romanized side by side
- **Urdu, Hindi, and Punjabi speakers** who want subtitles in their own script - or in natural Roman Urdu, not a robotic phonetic dump
- **Students & educators** captioning lecture recordings for accessibility
- **Creators reaching new audiences** who want a dub that keeps each speaker's own voice and the original music
- **Anyone who needs narration** in their own voice or a ready-made one, spoken from a text
- **Anyone replacing a voice** in a recording with their own saved voice or a ready-made one
- **Anyone in a low-connectivity environment** who needs captioning tools that work with zero internet after setup

If you've ever thought *"I just need subtitles for this file, without uploading it anywhere"* - this is for you.

---

## Why CC-Gen-Ultimate?

Most auto-captioning tools are cloud services in disguise: upload your file, wait in a queue, pay per minute, and hope nothing sensitive was in the audio. CC-Gen-Ultimate runs the entire pipeline - transcription, translation, and transliteration - on your own hardware.

- 🎯 **One simple flow** - drop files, pick a goal, press **Start**. Every other choice has a sensible default
- 🔒 **Works offline** - no accounts, no cloud sync, no telemetry; models download once, and the app's own connection is an update check you can turn off. The [privacy policy](PRIVACY.md) lists every connection
- ✏️ **Correct, don't redo** - edit a line and only that line is translated or spoken again
- 💾 **Nothing is lost** - every finished step and spoken line is saved as it's made. Stop, close the app, or lose power, and the project continues where it was
- 🎙️ **Accurate captions** - Whisper through `faster-whisper`, from a 75 MB `tiny` model up to `large-v3`, on the CPU or an NVIDIA GPU
- 🌍 **Built-in translation** - 13 languages with offline models; Automatic picks the best free one for each pair and checks that each line keeps its meaning
- ✍️ **Natural Roman Urdu** - a converter tuned for everyday spelling ("kya haal hai"), and 14 scripts in all
- 🗣️ **Dubbing that sounds like the original** - each speaker's voice is cloned in any of the 13 languages, Urdu included, and mixed over the original music and effects
- 🎤 **Your own voices** - record a voice sentence by sentence, with each one checked, or take it from a file or a project, then hear the clone, have it speak any text, and use it in other programs
- 🖥️ **Tuned to your PC** - a performance profile picks the models your GPU, memory, and processor run well
- ⚡ **Uses your GPU** - NVIDIA, AMD, and Intel GPUs speed up dubbing, and the CPU takes over if a GPU fails or runs out of memory
- 🔄 **Updates itself** - signed updates install when you close the app, and wait on mobile data unless you allow them

---

## Features

**Five goals on Home**

| Goal | What you get |
|---|---|
| **Captions** | Subtitles of what is said, in the language spoken |
| **Translate** | Subtitles in another of 13 languages |
| **Dub** | The video spoken in another language |
| **Change voice** | The same words in the same language, in another voice |
| **Transliterate** | The subtitles in another of 14 scripts, such as Urdu in Roman letters |

- **Files** - drop one file, many, or a whole folder; one goal applies to all of them, and they run one after another. A subtitle dropped with its video (`talk.mp4` and `talk_es.srt`) is used instead of a new transcript, and a subtitle on its own can be translated, transliterated, or spoken
- **Formats** - MP4, MKV, AVI, MOV, WebM, FLV, WMV, TS, M2TS, MP3, WAV, M4A, FLAC, AAC, OGG, WMA, and SRT, VTT, LRC, ASS, SSA, and SBV subtitles
- **Before Start** - one line says what will download, how large it is, and about how long the run takes

**Projects**

- **Player** - switch between **Original** and **New** while it plays; the line being said is highlighted, and clicking a line jumps to it
- **Lines** - correct what was heard or what the result says, choose who says a line, or have one line spoken again. **Update** redoes only what you changed
- **Speakers** - rename each speaker and give each one a voice
- **Check the text first** - a switch that stops the run before anything is spoken, so you can correct the text
- **Export subtitles** - SRT, WebVTT, ASS, SBV (YouTube), and LRC, laid out in up to two balanced lines of 42 characters (both adjustable)

**Dubbing**

- **Audio** - replace the original audio, add the dub as a second track, or save only the audio. An MP4 stays an MP4
- **Music and effects** - keep them, make them quieter, or remove them
- **Timing** - each sentence starts when the original does and is spoken a little faster when it needs to be
- **Line check** - every cloned line is heard back and spoken again if it came out unclear

**Voices**

- **My voices** - record a voice with a guided text in 13 languages, take it from a file, or save a speaker of a project, with the person's permission; the clone speaks beside the recording before you keep it. Export a voice to a file for a backup or another PC, or use it in other programs, once the person has read a sentence of consent aloud
- **Speak** - any text in your own voice or a stock voice, saved as MP3 or WAV; a change speaks only the sentences it touched. `ccgen speak` does it for scripts, one file for every line
- **Watermark** - cloned speech carries an inaudible mark that says a computer made it; **Settings > Dubbing** turns it off
- **Stock voices** - Kokoro and Piper voices, each with a sample to play and a label that says **Any use** or **Personal use only**

**The rest**

- **Workflow** - for repeated jobs: chain your own steps (for example Generate, Translate to Spanish, Dub) and run them on many files. It opens from **Settings > Advanced**
- **Command line** - `ccgen` does all of this from a terminal or a script. See [Command Line](#command-line)
- **Themes and keyboard** - System, Light, and Dark themes, and every action within reach of the keyboard

[How It Works](docs/how-it-works.md) explains each step, model, and voice.

---

## Screenshots

| Home | A dubbed project |
|---|---|
| ![Files waiting for a goal](./screenshots/dub.png) | ![A project's player, speakers, and lines](./screenshots/project.png) |

| Projects | Voices |
|---|---|
| ![Recent projects on Home](./screenshots/home.png) | ![Saved and stock voices](./screenshots/voices.png) |

| Recording a voice | Speaking a text |
|---|---|
| ![A sentence to read aloud, with the ones before it checked](./screenshots/recording.png) | ![A text, its voice, and the sentences spoken of it](./screenshots/speak.png) |

| Workflow | Dark theme | Settings |
|---|---|---|
| ![A workflow's steps and files](./screenshots/workflow.png) | ![A project in the dark theme](./screenshots/project_dark.png) | ![The performance profile](./screenshots/preferences_performance.png) |

---

## Download & Install

### Option 1 - Windows Package Manager (Coming Soon)

```powershell
winget install gfgRoyal.CCGenUltimate
```

*(Package submission follows the initial GitHub release - see [Roadmap](#roadmap).)*

### Option 2 - Installers

Once published, installers will be available on the [Releases](https://github.com/ShahFaisalGfG/CC-Gen-Ultimate/releases) page:

| Package | Admin Required | Best For |
| --- | :---: | --- |
| `CC-Gen-Ultimate_<version>_system_installer.exe` | ✅ | Shared / corporate machines |
| `CC-Gen-Ultimate_<version>_user_installer.exe` | ❌ | Personal machines - recommended |
| `CC-Gen-Ultimate_<version>_portable.7z` | ❌ | Running without installing: unpack the folder anywhere. It can't update itself |

The installers show the [privacy policy](PRIVACY.md) before they install.

The system installer puts the app in `C:\Program Files\CC-Gen-Ultimate` and the per-user installer in `%LOCALAPPDATA%\Programs\CC-Gen-Ultimate`. Uninstalling a per-user copy also removes your settings, workflows, and logs (`%APPDATA%\CC-Gen-Ultimate`) and the translation models, stock voices, downloaded updates, and the text on **Speak** (`%LOCALAPPDATA%\CC-Gen-Ultimate`), and asks before it removes your projects and saved voices. Uninstalling the all-users copy keeps each user's data, and the system installer keeps your settings, projects, voices, and models when it replaces a per-user copy. The Hugging Face and Argos model caches, which other programs can share, and the subtitles and dubbed files you made always stay.

GitHub accepts release files under 2 GiB, so an installer above that size comes with parts named `..._installer-1.bin`, `-2.bin`, and so on: download them into the same folder as the `.exe` and run the `.exe`. A large portable archive is split the same way into `.7z.001`, `.7z.002`, ...; open the `.001` with 7-Zip. The `..._patch_installer.exe` files are small updates for the in-app updater, not for installing from scratch.

Each installer comes in three editions, which differ only in the GPUs that speech recognition and voice cloning can use:

| Edition | File names | GPUs for speech recognition and voice cloning |
|---|---|---|
| Standard | `..._installer.exe` | NVIDIA GeForce GTX 10 series up to RTX 50 |
| Legacy NVIDIA | `..._nvidia_legacy_..._installer.exe` | Older NVIDIA GPUs such as the GTX 750 and 900 series and the GeForce 940MX, up to RTX 40 |
| Intel GPU | `..._intel_gpu_..._installer.exe` | Intel Arc and Core Ultra graphics |

Every edition runs Piper and Kokoro voices on any DirectX 12 GPU (NVIDIA, AMD, or Intel), and everything falls back to the CPU when no GPU is available. If your NVIDIA GPU is outside an edition's range, **Settings > Performance** says which edition can use it.

Models download automatically on first use and stay on the PC, so nothing needs the internet afterwards. **Models** in the title bar lists them all with their sizes, download and remove buttons, and **Try again** for a download that failed; an interrupted download continues where it stopped.

### Option 3 - Linux

| Package | Best For |
| --- | --- |
| `ccgen_<version>_cpu_amd64.deb` | Ubuntu, Debian, Linux Mint, and others that use `apt` |
| `CC-Gen-Ultimate_<version>_cpu_x86_64.AppImage` | Every other distribution, without installing |

Both need a 64-bit distribution from 2022 or later and run every model on the processor. [CC-Gen-Ultimate on Linux](docs/linux.md) has the details.

### Updating

CC-Gen-Ultimate updates itself. Once a day it asks GitHub whether a newer version is out; an installed copy downloads the update for its own edition in the background and installs it when you close the app (an all-users install asks for administrator approval first). When the release's bundled runtime (PyTorch, CUDA, and the other libraries) matches the installed one, the update is a patch of tens of megabytes instead of the whole installer. Before anything runs, the update's publisher signature and the SHA-256 checksum of every file are checked. **Restart now** in the notice installs at once; a running job is never cut short. On mobile data or another metered connection, the download waits until you're off it, unless **Update on metered connections** is on; **Update** in the notice still downloads it there. The portable folder shows a link to the new release instead. Checking and installing can each be turned off in **Settings > Updates**.

---

## Quick Start

1. **Drop** a video, audio, or subtitle file on **Home** (or press **Ctrl+O**)
2. **Pick a goal** - Captions, Translate, Dub, Change voice, or Transliterate - and its language, voice, or script
3. Press **Start** (**Ctrl+Enter**). One file opens as a project at once, with a player beside its lines; several run one after another, and each opens from **Home**
4. **Correct** any line, then press **Update**; only that line is made again

From File Explorer, right-click videos or audio for **Generate Subtitles with CC-Gen-Ultimate**, or subtitle files for **Translate** or **Transliterate with CC-Gen-Ultimate** (an installer option). Files opened while the app is already open join it instead of starting a second copy.

Finished files are written next to the original, or to the folder chosen under **More options > Save to**, and are named by what they contain: `video.srt` (captions), `video_ur.srt` (translated to Urdu), `video_tr_ur_roman.srt` (Urdu in Roman letters), and `video_dub_ur.mp4` (dubbed in Urdu). **Show files** in a project takes you to them.

### Keyboard shortcuts

| Shortcut | Action |
|---|---|
| **Ctrl+O** / **Ctrl+Shift+O** | Add files / add a folder |
| **Ctrl+Enter** or **F5** | Start, update the open project, or speak the text on **Voices > Speak**; while a line is edited, **Ctrl+Enter** saves it |
| **Esc** | Stop (asks first; what was finished is kept) |
| **Ctrl+1** / **Ctrl+2** | Home / Voices |
| **Alt+Left** | Back to Home from a project |
| **Ctrl+,** / **Ctrl+M** / **F1** | Settings / Models / About |

---

## Profiles, Models, and Languages

Pick the installer edition that matches your GPU when you download (see [Option 2 - Installers](#option-2---installers)); the app sets up everything else.

- **Performance profile** - the first time the app starts, it measures your GPU, memory, and processor and picks a profile; every model picker's **Automatic** choice follows it:
  - **Maximum quality** - an NVIDIA GPU with 8 GB or more: the largest, most accurate models
  - **Balanced** - a GPU with 4-8 GB, or 8+ CPU cores and 16 GB RAM: near-best accuracy in a fraction of the time
  - **Light** - any other PC: the fastest models that still meet the quality bar

  Change it under **Settings > Performance**, or pick a model yourself under **Settings > Advanced**.
- **Languages** - speech in Arabic, Chinese, English, French, German, Hindi, Japanese, Korean, Portuguese, Russian, Spanish, Turkish, or Urdu (or Auto-detect) becomes subtitles, which translate into and dub in any of these 13 languages. Transliteration converts between 14 scripts, including Urdu and natural Roman Urdu.
- **Translation** - **Automatic** picks the best free model for each language pair. NLLB-200 allows non-commercial use only and asks once for your agreement.
- **Voices** - **Automatic** clones each original speaker with OmniVoice, which speaks all 13 languages, Urdu included, and is best with an NVIDIA GPU. ZONOS3-Mini clones voices too, and allows any use; in Arabic, Chinese, Hindi, Japanese, Korean, and Urdu it needs a voice recorded in that language to be clear. Kokoro and Piper stock voices are smaller and fast on any PC; Japanese and Chinese have voice cloning only.
- **Licences** - OmniVoice and XTTS-v2 allow non-commercial use only, and each stock voice has its own licence. **Voices** labels every stock voice **Any use**, **Personal use only**, or **Check its licence**: for work you sell or advertise with, choose one marked **Any use**, or clone voices with ZONOS3-Mini.

[How It Works](docs/how-it-works.md) has the full profile table, the Whisper model sizes, every translation model, both transliteration engines, and every dubbing voice with its download size and languages.

---

## Command Line

`ccgen` does what the app does, from a terminal or a script, starting from the options saved in **Settings**. It sits beside `CC-Gen-Ultimate.exe` in the installed folder and in the portable folder; the installers can add it to PATH (**Add the ccgen command to PATH**, off by default).

```powershell
ccgen generate "D:\Videos\talk.mp4"                          # talk.srt
ccgen translate "D:\Videos\talk.mp4" --to ur                  # transcribes, then talk_ur.srt
ccgen dub "D:\Videos\talk.mp4" --to es --voice stock           # talk_dub_es.mp4, with the original music
ccgen projects list                                           # the projects on Home, to correct and continue
ccgen voices list --language ur                               # the voices that speak Urdu
ccgen --help                                                  # every command; ccgen dub --help for its options
```

[Command Line](docs/command-line.md) has more examples, the `--json` output, exit status, model licences, and the Agent Skill that teaches AI coding agents to use `ccgen`.

---

## Settings

Open **Settings** (**Ctrl+,**) to set what new projects start from, in seven sections: **General**, **Dubbing**, **Subtitles**, **Performance**, **Advanced** (models, devices, and the Workflow page), **Updates**, and **Logs**. Each change is saved as you make it.

[Settings](docs/settings.md) lists every setting with its key and default, and where the app keeps its logs, voices, and models.

---

## Privacy & Offline Guarantees

- ❌ No telemetry or usage reporting
- ❌ No cloud sync, no file uploads
- ❌ No accounts or registration required
- ❌ No third-party analytics or tracking
- ✅ All processing - transcription, translation, transliteration, dubbing - runs on your own CPU or GPU
- ✅ Models are downloaded once, from their original open-source hosts (Hugging Face, GitHub, and Argos Translate), and cached locally forever after
- ✅ The app's own connection is the update check: at most once a day, one request to GitHub carrying the app's name and version, never your media, subtitles, or settings. Turn it off in **Settings > Updates**, where **Update on metered connections** (off by default) decides whether an update downloads on mobile data or another metered connection
- ✅ The [privacy policy](PRIVACY.md) lists every connection, including the checks two model libraries make while loading a model
- ✅ An update installs only when its publisher signature (ECDSA P-256) and every file's SHA-256 checksum match

The app runs its models in a second process on the same PC and talks to it over `127.0.0.1` only, so your media and subtitles never leave your machine.

---

## Troubleshooting

| Issue | Solution |
|---|---|
| First run is slow | The selected Whisper/translation/transliteration model is downloading - this only happens once per model |
| Slow transcription on CPU | Use a smaller model (`base`/`small`), or `large-v3-turbo` on an NVIDIA GPU, or the Light profile under **Settings > Performance**. On a PC with four or fewer processor threads, turning off **Keep the PC responsive** there gives the model the thread it leaves free, at the cost of a slower PC while it runs |
| GPU isn't used | Install the CUDA 12 and cuDNN 9 runtime libraries; with **Run on: Automatic** the app falls back to the CPU when they're missing (the status line shows "Model ready (CPU)"). An older NVIDIA GPU may also be slower than the CPU, which Automatic measures and avoids |
| "needs the Legacy NVIDIA edition" | Your NVIDIA GPU is older than this edition supports (for example a GeForce 940MX or GTX 900 series card); install the Legacy NVIDIA edition to use it |
| A project failed | Open it to read why, then choose **Try again**; it continues from what was finished |

[Troubleshooting](docs/troubleshooting.md) covers every other message and problem, including translation, dubbing, and startup errors.

Still stuck? [Open an issue](https://github.com/ShahFaisalGfG/CC-Gen-Ultimate/issues) with your log output and CC-Gen-Ultimate version - I'll get back to you.

---

## Roadmap

| Target | Plan |
|---|---|
| **v1.0.0** | Initial release on GitHub Releases - system & user installers for Windows, and an AppImage and a `.deb` for Linux |
| **Shortly after** | `winget` package submission, once the standard installer fits in one file under GitHub's 2 GiB limit |
| **Later** | A Linux package for NVIDIA GPUs |
| **Later** | macOS package (`.dmg` / Homebrew) |
| **Later** | Android release |

Have a feature idea or a use case not covered above? [Open an issue](https://github.com/ShahFaisalGfG/CC-Gen-Ultimate/issues).

---

## For Developers

CC-Gen-Ultimate is a Python 3.12 app with a PySide6 + QML interface. Contributions of all kinds are welcome - bug reports, fixes, new features, translations, or just improving a sentence in the docs. For significant changes, please [open an issue](https://github.com/ShahFaisalGfG/CC-Gen-Ultimate/issues) first to discuss the approach.

- [How It Works](docs/how-it-works.md) - the steps of each goal, the performance profiles, and every model, language, and voice
- [Settings](docs/settings.md) - every setting, its key, and its default
- [Command Line](docs/command-line.md) - `ccgen` examples, output, and the Agent Skill; the full reference is [commands.md](skills/ccgen/references/commands.md)
- [CC-Gen-Ultimate on Linux](docs/linux.md) - packages, the command, and where the files are
- [The voice format](docs/voice-format.md) - the files of a saved or exported voice, for programs that read them
- [Development](docs/development.md) - running from source, tests and checks, building installers, and contributing
- [Troubleshooting](docs/troubleshooting.md) - every known problem and its fix

---

## License & Credits

The source code is released under the [MIT License](LICENSE) - free to use, modify, and distribute. The installers bundle GPL-3.0 dubbing components (Piper and eSpeak NG), so the distributed app is conveyed under GPL-3.0-or-later terms; see [Third-Party Notices](THIRD_PARTY_NOTICES.md) for every bundled library and downloaded model and its licence.

Built with faster-whisper, CTranslate2, OPUS-MT (University of Helsinki), Hy-MT2 (Tencent) on llama.cpp, NLLB-200, MADLAD-400, sentence-transformers' multilingual MiniLM, argostranslate, indic-transliteration, the transformers/PyTorch ecosystem, OmniVoice (k2-fsa), ZONOS3-Mini (Zyphra) on llama.cpp, Coqui XTTS-v2, Kokoro, Piper, and Bandit v2. OmniVoice's audio codec is built with Higgs Materials licensed from Boson AI USA, Inc. and Meta Llama 3 (see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)).

Built with ❤️ by **Shah Faisal** · [Portfolio](https://shahfaisalgfg.github.io/) · [shahfaisalgfg@gmail.com](mailto:shahfaisalgfg@gmail.com)

---

## Support the Project

CC-Gen-Ultimate is free and will always stay free. If it's saved you time or helped you caption something that mattered, here are a few ways to give back:

- ⭐ **Star the repo** - it takes two seconds and helps others find the project
- 🐛 **Report a bug** - honest feedback makes the tool better for everyone
- 💡 **Suggest a feature** - if you need it, chances are someone else does too
- 🔁 **Share it** - tell a friend, post it in a forum, or mention it in a blog post
- 🛠️ **Contribute code** - PRs are always welcome; see [Contributing](docs/development.md#contributing)

**[★ Star CC-Gen-Ultimate on GitHub](https://github.com/ShahFaisalGfG/CC-Gen-Ultimate)**

---

*Your media. Your machine. Your subtitles.* 🎬
