<div align="center">

![CC-Gen-Ultimate Logo](ccgen/assets/icons/Square150x150Logo.scale-100.png)

# CC-Gen-Ultimate

**Free, open-source, fully offline subtitle and dubbing studio - transcribe, translate, transliterate, and dub any video or audio file, entirely on your machine.**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D4.svg?logo=windows&logoColor=white)](#download--install)
[![Status](https://img.shields.io/badge/Status-Pre--release-orange.svg)](#roadmap)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB.svg?logo=python&logoColor=white)](pyproject.toml)

</div>

---

CC-Gen-Ultimate is a **free, open-source** desktop app that turns any video or audio file into accurate subtitles and dubbed audio - automatically, and **entirely offline**. It transcribes speech with OpenAI's Whisper, translates subtitles into another language, transliterates them into a different script (including natural, colloquial Roman Urdu - not academic transliteration), and dubs them back onto the video, cloning each original speaker's voice. Each job has its own tab, and the Workflow tab chains them: generate, translate, then dub, in one run. No account, no cloud upload, no subscription, no telemetry. Ever.

> *Your media. Your machine. Your subtitles.*

> **Status:** version 1.0.0 is the first Windows release (installers on GitHub Releases), with a [winget](#download--install) package to follow. See the [Roadmap](#roadmap) for what's next, including Linux, macOS, and Android.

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
    - [Updating](#updating)
  - [Quick Start](#quick-start)
    - [Keyboard shortcuts](#keyboard-shortcuts)
  - [Profiles, Models, and Languages](#profiles-models-and-languages)
  - [Command Line](#command-line)
  - [Settings \& Preferences](#settings--preferences)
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
- **Creators reaching new audiences** who want a dubbed track that keeps each speaker's own voice
- **Anyone in a low-connectivity environment** who needs captioning tools that work with zero internet after setup

If you've ever thought *"I just need subtitles for this file, without uploading it anywhere"* - this is for you.

---

## Why CC-Gen-Ultimate?

Most auto-captioning tools are cloud services in disguise: upload your file, wait in a queue, pay per minute, and hope nothing sensitive was in the audio. CC-Gen-Ultimate runs the entire pipeline - transcription, translation, and transliteration - on your own hardware.

- 🔒 **Works offline** - no accounts, no cloud sync, no telemetry; models download once, and the app's own connection is an update check you can turn off. The [privacy policy](PRIVACY.md) lists every connection
- 🔄 **Updates itself** - checks once a day and installs a new version when you close it, only after its publisher signature checks out; when only the app changed, the update is a small patch instead of the whole installer. On mobile data or another metered connection it waits, unless you allow it
- 🎙️ **Whisper-accurate transcription** - powered by `faster-whisper`, from a 75 MB `tiny` model up to `large-v3`, including the fast `large-v3-turbo`, on CPU or NVIDIA GPU
- 🌍 **Built-in translation** - 13 target languages via fully offline neural machine translation; Automatic picks the best free model for each language pair (OPUS-MT, Hy-MT2), with NLLB-200, MADLAD-400, and Argos to choose from, plus a meaning check that keeps each line faithful to the original
- ✍️ **Natural Roman Urdu, not academic transliteration** - a dedicated converter tuned for colloquial spelling ("kya haal hai", not diacritic-laden Sanskrit-style romanization)
- 🔀 **Two transliteration engines** - a fast rule-based converter and an optional neural engine for higher-quality output, your choice
- 🗣️ **Dubbing with voice cloning** - speak translated subtitles in each original speaker's voice with native pronunciation in all 13 languages, Urdu included (OmniVoice), or with XTTS-v2, natural Kokoro, or light Piper voices, added to the video as a new audio track
- 🖥️ **Tuned to your PC** - a performance profile, recommended from your GPU, memory, and processor, picks the best models a PC runs well: the largest on a strong NVIDIA GPU, lighter ones on an ordinary laptop
- ⚡ **Uses your GPU** - NVIDIA, AMD, Intel, and Apple Silicon GPUs speed up dubbing; Kokoro and Piper voices run on whichever device is fastest, OmniVoice uses a strong GPU straight away and times a smaller one against the CPU, and the CPU takes over if a GPU can't run a voice
- 🎨 **Modern, clean UI** - PySide6 + QML with System, Light, and Dark themes
- 📦 **Two install modes** - system-wide and per-user (no admin required)
- 📺 **Live progress** - watch each subtitle and its translation appear as it's produced, no black-box waiting

---

## Features

- **One tab per job** - Generate, Translate, Transliterate, and Dub each have their own queue, settings, and Start button, and each works from a video or audio file alone: Translate, Transliterate, and Dub transcribe it first, so no tab needs another tab's output
- **Generate** - drag in video/audio files, get word-timestamped subtitles via `faster-whisper`; runs on an NVIDIA GPU automatically when CUDA is available, otherwise on the CPU
- **Readable subtitle layout** - speech is split into cues of up to two balanced 42-character lines, breaking at sentence ends, commas, and pauses, with a comfortable minimum display time and no overlapping cues (line length and line count are configurable)
- **Translate** - translate videos, audio, or subtitle files into any of 13 supported languages, fully offline, models auto-downloaded once; whole sentences are translated and mapped back onto the subtitle timing, and pairs without a direct model are bridged through English. Videos are transcribed first in the **Spoken language** (or one detected from the speech). See [Translation Models](docs/how-it-works.md#translation-models)
- **Subtitle language** - every subtitle in a queue shows its language. It is read from the file name (`movie_en.srt`, `movie.en.srt`, `movie-en.srt`, `movie (English).srt`, `movie.eng.srt`, `movie.pt-BR.srt`, `movie.en.forced.srt`) or from the tab a file was sent from, and shows as **Auto (English)**; pick another language if it's wrong. A name without a language needs one chosen before the run. Select several files to set them all at once, from the row or from the right-click **Language** menu
- **Transliterate** - convert videos, audio, or subtitle files between 14 scripts, including a purpose-built Urdu ⇄ Roman Urdu converter, with a lightweight rule-based engine or a higher-quality neural engine. Videos convert from the script of the language spoken; **Automatic (from the language)** does the same for subtitles
- **Dub** - add a video, choose its **Spoken language** (or Auto-detect) and the language to **Dub into**, and the app transcribes, translates when the languages differ, and speaks it. The speech is added as a new, language-tagged audio track (`movie_dub_es.mkv`), keeping the original audio, subtitles, and chapters; or saved as a separate WAV file. A subtitle added with its video (`movie.mp4` + `movie_es.srt`) is spoken instead of a transcript, and translated first if needed; right-click the video and choose **Transcribe instead** to drop it. Every cloned line is heard back and spoken again if it came out garbled. See [Dubbing Voices](docs/how-it-works.md#dubbing-voices)
- **Performance profiles** - Maximum quality, Balanced, or Light, chosen for your PC on first start and changeable in Preferences, or Custom to choose every model yourself; every model picker's **Automatic** choice follows it, and picking a model yourself overrides it for that feature. See [Performance Profiles](docs/how-it-works.md#performance-profiles)
- **Keep the PC responsive** - on by default: models running on the processor leave one of its threads free for Windows, so the PC stays quick to use during long jobs. Nothing else is held back, and work on a GPU is unaffected
- **Workflow** - build a chain of steps (for example Generate, then Translate to Spanish, then Dub), add, remove, and reorder steps, and choose which earlier step each one reads; every queued file runs through every step
- **Send to another tab** - right-click a finished file to hand its results to Translate, Transliterate, or Dub, together with their language
- **Multi-file queues** - add files or entire folders (including subfolders; thousands of files load in about a second), drag-and-drop supported; files run one after another, in the order they were added, with per-file progress, errors, and notes, and Cancel keeps the rest of the queue for later. The queue shows what is happening first: the file being processed, then failed files, then the files still to come (a stopped file runs again with the next Start), then the finished ones, each group in the order the files were added; a file glides to its new place as its status changes. Tabs can run at the same time; their jobs take turns so they never compete for the GPU
- **Batch-friendly formats** - accepts MP4, MKV, AVI, MOV, WebM, FLV, WMV, TS, M2TS, MP3, WAV, M4A, FLAC, AAC, OGG, WMA, and subtitle files (SRT, VTT, LRC, ASS, SSA, SBV)
- **Standard subtitle output** - SRT, WebVTT, ASS, SBV (YouTube), and LRC, saved next to each source file or in a folder you choose
- **Live results** - each line, its translation, and its transliteration appear in the Results view as they're produced
- **Global Settings** - persisted defaults for every tab, so new jobs and new workflow steps start exactly how you like them
- **Detailed logging** - warnings-only or full activity logs saved locally, openable and clearable from Preferences
- **Live theme switching** - System / Light / Dark, following Windows changes while the app is open
- **Keyboard friendly** - every action has a shortcut or is reachable with Tab, with visible focus; tooltips name the icon buttons and explain the choices that need it, in the window's own theme. Controls ease between states, and stay still while Windows' **Animation effects** setting is off

---

## Screenshots

| Generate | Dub |
|---|---|
| ![Videos queued for subtitles](./screenshots/generate.png) | ![A dub's voices and languages](./screenshots/dub.png) |

| Workflow | Preferences |
|---|---|
| ![Steps that run on every file](./screenshots/workflow.png) | ![The performance profile](./screenshots/preferences_performance.png) |

| Dark theme | Dark theme |
|---|---|
| ![Lines and their translations as they are made](./screenshots/results_dark.png) | ![Transliteration in the dark theme](./screenshots/transliterate_dark.png) |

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

The system installer puts the app in `C:\Program Files\CC-Gen-Ultimate` and the per-user installer in `%LOCALAPPDATA%\Programs\CC-Gen-Ultimate`. Uninstalling a per-user copy also removes your settings, workflows, and logs (`%APPDATA%\CC-Gen-Ultimate`) and the translation models, voices, and downloaded updates (`%LOCALAPPDATA%\CC-Gen-Ultimate`). Uninstalling the all-users copy keeps each user's data, and the system installer keeps your settings, workflows, logs, and models when it replaces a per-user copy. The Hugging Face and Argos model caches, which other programs can share, and the subtitles and dubbed files you made always stay.

GitHub accepts release files under 2 GiB, so an installer above that size comes with parts named `..._installer-1.bin`, `-2.bin`, and so on: download them into the same folder as the `.exe` and run the `.exe`. A large portable archive is split the same way into `.7z.001`, `.7z.002`, ...; open the `.001` with 7-Zip. The `..._patch_installer.exe` files are small updates for the in-app updater, not for installing from scratch.

Each installer comes in three editions, which differ only in the GPUs that speech recognition and voice cloning can use:

| Edition | File names | GPUs for speech recognition and voice cloning |
|---|---|---|
| Standard | `..._installer.exe` | NVIDIA GeForce GTX 10 series up to RTX 50 |
| Legacy NVIDIA | `..._nvidia_legacy_..._installer.exe` | Older NVIDIA GPUs such as the GTX 750 and 900 series and the GeForce 940MX, up to RTX 40 |
| Intel GPU | `..._intel_gpu_..._installer.exe` | Intel Arc and Core Ultra graphics |

Every edition runs Piper and Kokoro voices on any DirectX 12 GPU (NVIDIA, AMD, or Intel), and everything falls back to the CPU when no GPU is available. If your NVIDIA GPU is outside an edition's range, **Preferences > Performance** says which edition can use it.

Models (`faster-whisper`, translation models, transliteration models, and dubbing voices) download automatically on first use and are cached locally - no repeated downloads, no internet required afterward. **Models** in the title bar lists them all with their sizes, download and remove buttons, the download speed, and **Try again** for a download that failed; each download checks for free space first, and the main window's run bar shows downloads in progress. Before **Start**, the run bar says what a first run will download and about how long it takes.

### Updating

CC-Gen-Ultimate updates itself. Once a day it asks GitHub whether a newer version is out; an installed copy downloads the update for its own edition in the background and installs it when you close the app (an all-users install asks for administrator approval first). When the release's bundled runtime (PyTorch, CUDA, and the other libraries) matches the installed one, the update is a patch of tens of megabytes instead of the whole installer. Before anything runs, the update's publisher signature and the SHA-256 checksum of every file are checked. **Restart now** in the notice installs at once; a running job is never cut short. On mobile data or another metered connection, the download waits until you're off it, unless **Update on metered connections** is on; **Update** in the notice still downloads it there. The portable folder shows a link to the new release instead. Checking and installing can each be turned off in **Preferences > Updates**.

---

## Quick Start

1. **Generate** - on the **Generate** tab, drag & drop videos or folders (or use **Add files** / **Add folder**), check the model and language, and click **Start** (or press **Ctrl+Enter**). Subtitles stream into **Results**
2. **Translate** - right-click a finished file and choose **Send the result to > Translate tab**, pick the target language, and click **Start**
3. **Dub** - add the video to the **Dub** tab (or send the translation there; it pairs with its video automatically), choose the language to dub into and the voices (voice cloning is the default), and click **Start**
4. **Or do it all at once** - on the **Workflow** tab, keep the starter steps (Generate, then Translate), add a **Dub** step, queue your videos, and click **Start**

From File Explorer, right-click videos or audio for **Generate Subtitles with CC-Gen-Ultimate**, or subtitle files for **Translate** or **Transliterate with CC-Gen-Ultimate** (an installer option). Files opened while the app is already open join its queue instead of starting a second copy.

Output files are written next to the input (or to the folder chosen under **Output > Save to**), named by what they contain: `video.srt` (original), `video_ur.srt` (translated to Urdu), `video_tr_ur_roman.srt` (transliterated Urdu → Roman), `video_dub_ur.mkv` (dubbed in Urdu). When the run ends, **Open output folder** takes you straight to them.

### Keyboard shortcuts

| Shortcut | Action |
|---|---|
| **Ctrl+O** / **Ctrl+Shift+O** | Add files / add a folder |
| **Ctrl+Enter** or **F5** | Start processing the queue |
| **Esc** | Stop (asks first; the file being processed and the rest stay queued) |
| **Ctrl+1** to **Ctrl+5** | Generate / Translate / Transliterate / Dub / Workflow tab |
| **Ctrl+,** / **Ctrl+M** / **F1** | Preferences / Manage Models / About |
| **Up/Down**, **Shift+Up/Down**, **Space**, **Ctrl+A**, **Delete** | Move, extend, toggle, select all, and remove files in the queue |
| **Menu key** or **Shift+F10** | Context menu for the current file |

---

## Profiles, Models, and Languages

Pick the installer edition that matches your GPU when you download (see [Option 2 - Installers](#option-2---installers)); the app sets up everything else.

- **Performance profile** - the first time the app starts, it measures your GPU, memory, and processor and picks a profile; every model picker's **Automatic** choice follows it:
  - **Maximum quality** - an NVIDIA GPU with 8 GB or more: the largest, most accurate models
  - **Balanced** - a GPU with 4-8 GB, or 8+ CPU cores and 16 GB RAM: near-best accuracy in a fraction of the time
  - **Light** - any other PC: the fastest models that still meet the quality bar

  Change it under **Preferences > Performance**, choose **Custom** to pick every model yourself, or pick a model on any tab to override the profile for that feature only.
- **Languages** - speech in Arabic, Chinese, English, French, German, Hindi, Japanese, Korean, Portuguese, Russian, Spanish, Turkish, or Urdu (or Auto-detect) becomes subtitles, which translate into and dub in any of these 13 languages. Transliteration converts between 14 scripts, including Urdu and natural Roman Urdu.
- **Translation** - **Automatic** picks the best free model for each language pair. NLLB-200 allows non-commercial use only and asks once for your agreement.
- **Dubbing voices** - voice cloning with OmniVoice speaks all 13 languages, Urdu included, in each original speaker's voice and is best with an NVIDIA GPU; **Automatic** uses it on every profile, in its fast mode on Balanced and Light. Kokoro and Piper stock voices are smaller and fast on any PC. OmniVoice and XTTS-v2 allow non-commercial use only, and Japanese and Chinese are dubbed with voice cloning only.

[How It Works](docs/how-it-works.md) has the full profile table, the Whisper model sizes, every translation model, both transliteration engines, and every dubbing voice with its download size and languages.

---

## Command Line

`ccgen` does what the tabs do, from a terminal or a script: it starts from the options saved in **Preferences**, builds each file's job the way the tab does, and writes the same files. It sits beside `CC-Gen-Ultimate.exe` in the installed folder and in the portable folder; the installers can add it to PATH (**Add the ccgen command to PATH**, off by default).

```powershell
ccgen generate "D:\Videos\talk.mp4"                          # talk.srt
ccgen translate "D:\Videos\talk.mp4" --to ur                  # transcribes, then talk_ur.srt
ccgen dub "D:\Videos\talk.mp4" --to es --voices kokoro          # talk_dub_es.mkv
ccgen workflow "D:\Videos" --preset "Urdu subtitles"           # a workflow saved in the Workflow tab
ccgen --help                                                  # every command; ccgen generate --help for its options
```

[Command Line](docs/command-line.md) has more examples, the `--json` output, exit status, model licences, and the Agent Skill that teaches AI coding agents to use `ccgen`.

---

## Settings & Preferences

Open **Preferences** (**Ctrl+,**) to set the defaults every tab and new workflow step starts from, in nine sections: **General**, **Performance**, **Transcription**, **Translation**, **Transliteration**, **Dubbing**, **Subtitles**, **Updates**, and **Logs**. Each change is saved as you make it, and changes you make on a tab stay in place for that session. All settings persist to `%APPDATA%\CC-Gen-Ultimate\settings.json`.

[Settings](docs/settings.md) lists every setting with its key and default, and where the app keeps its logs, voices, and models.

---

## Privacy & Offline Guarantees

- ❌ No telemetry or usage reporting
- ❌ No cloud sync, no file uploads
- ❌ No accounts or registration required
- ❌ No third-party analytics or tracking
- ✅ All processing - transcription, translation, transliteration, dubbing - runs on your own CPU or GPU
- ✅ Models are downloaded once, from their original open-source hosts (Hugging Face, GitHub, and Argos Translate), and cached locally forever after
- ✅ The app's own connection is the update check: at most once a day, one request to GitHub carrying the app's name and version, never your media, subtitles, or settings. Turn it off in **Preferences > Updates**, where **Update on metered connections** (off by default) decides whether an update downloads on mobile data or another metered connection
- ✅ The [privacy policy](PRIVACY.md) lists every connection, including the checks two model libraries make while loading a model
- ✅ An update installs only when its publisher signature (ECDSA P-256, checked with Windows' own crypto) and every file's SHA-256 checksum match

CC-Gen-Ultimate's UI talks to a small local backend embedded in the same app process, bound only to `127.0.0.1`, so your media and subtitles never leave your machine.

---

## Troubleshooting

| Issue | Solution |
|---|---|
| First run is slow | The selected Whisper/translation/transliteration model is downloading - this only happens once per model |
| Slow transcription on CPU | Use a smaller model (`base`/`small`), or `large-v3-turbo` on an NVIDIA GPU, or the Light profile under **Preferences > Performance**. On a PC with four or fewer processor threads, turning off **Keep the PC responsive** there gives the model the thread it leaves free, at the cost of a slower PC while it runs |
| GPU isn't used | Install the CUDA 12 and cuDNN 9 runtime libraries; with **Run on: Automatic** the app falls back to the CPU when they're missing (the status line shows "Model ready (CPU)"). An older NVIDIA GPU may also be slower than the CPU, which Automatic measures and avoids |
| "needs the Legacy NVIDIA edition" | Your NVIDIA GPU is older than this edition supports (for example a GeForce 940MX or GTX 900 series card); install the Legacy NVIDIA edition to use it |
| A file shows "Failed" | Hover it to read the error; failed files run again on the next Start |

[Troubleshooting](docs/troubleshooting.md) covers every other message and problem, including translation, dubbing, and startup errors.

Still stuck? [Open an issue](https://github.com/ShahFaisalGfG/CC-Gen-Ultimate/issues) with your log output and CC-Gen-Ultimate version - I'll get back to you.

---

## Roadmap

| Target | Plan |
|---|---|
| **v1.0.0** | Initial Windows release - system & user Inno Setup installers on GitHub Releases |
| **Shortly after** | `winget` package submission, once the standard installer fits in one file under GitHub's 2 GiB limit |
| **Later** | Linux packages (Flatpak / AppImage) |
| **Later** | macOS package (`.dmg` / Homebrew) |
| **Later** | Android release |

Have a feature idea or a use case not covered above? [Start a discussion](https://github.com/ShahFaisalGfG/CC-Gen-Ultimate/discussions).

---

## For Developers

CC-Gen-Ultimate is a Python 3.12 app with a PySide6 + QML interface. Contributions of all kinds are welcome - bug reports, fixes, new features, translations, or just improving a sentence in the docs. For significant changes, please [open an issue](https://github.com/ShahFaisalGfG/CC-Gen-Ultimate/issues) first to discuss the approach.

- [How It Works](docs/how-it-works.md) - the steps each tab runs, the performance profiles, and every model, language, and voice
- [Settings](docs/settings.md) - every setting, its key, and its default
- [Command Line](docs/command-line.md) - `ccgen` examples, output, and the Agent Skill; the full reference is [commands.md](skills/ccgen/references/commands.md)
- [Development](docs/development.md) - running from source, tests and checks, building installers, and contributing
- [Troubleshooting](docs/troubleshooting.md) - every known problem and its fix

---

## License & Credits

The source code is released under the [MIT License](LICENSE) - free to use, modify, and distribute. The installers bundle GPL-3.0 dubbing components (Piper and eSpeak NG), so the distributed app is conveyed under GPL-3.0-or-later terms; see [Third-Party Notices](THIRD_PARTY_NOTICES.md) for every bundled library and downloaded model and its licence.

Built with faster-whisper, CTranslate2, OPUS-MT (University of Helsinki), Hy-MT2 (Tencent) on llama.cpp, NLLB-200, MADLAD-400, sentence-transformers' multilingual MiniLM, argostranslate, indic-transliteration, the transformers/PyTorch ecosystem, OmniVoice (k2-fsa), Coqui XTTS-v2, Kokoro, and Piper. OmniVoice's audio codec is built with Higgs Materials licensed from Boson AI USA, Inc. and Meta Llama 3 (see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)).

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
