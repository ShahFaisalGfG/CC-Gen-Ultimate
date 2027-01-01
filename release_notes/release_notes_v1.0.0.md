# CC-Gen-Ultimate v1.0.0 - Release Notes

**Status:** Stable · **Platform:** Windows 10 / 11, and Linux with glibc 2.35 or later (64-bit)

---

The first release of CC-Gen-Ultimate, a free and open-source studio for subtitles and dubbing that works offline. Drop a video, an audio file, or subtitles, pick what you want, and press **Start**. Nothing is uploaded, and there is no account.

---

## What it does

| Goal | What you get |
|---|---|
| **Captions** | Subtitles of what is said, in the language spoken |
| **Translate** | Subtitles in another of 13 languages |
| **Dub** | The video spoken in another language, over its own music and effects |
| **Change voice** | The same words in another voice |
| **Transliterate** | The subtitles in another of 14 scripts, such as Urdu in Roman letters |

The **Voices** page saves voices and speaks any text with them ([Voice Studio](#voice-studio)).

One goal applies to one file, many, or a whole folder. Home remembers your last choices, so the usual job is: drop a file, press **Start**.

## Highlights

- **Correct, don't redo.** Every file opens as a project with a player beside its lines. Edit a line, press **Update**, and only that line is translated or spoken again.
- **Nothing is lost.** Each finished step and each spoken line is saved as it is made. After a stop, a crash, or a power cut, **Continue** goes on from there.
- **Dubs in the speakers' own voices.** The app tells the speakers apart and clones each one's voice in any of the 13 languages, Urdu included. Every cloned line is heard back and spoken again if it came out unclear. Stock voices are smaller and fast on any PC.
- **The music stays.** Voices are separated from the music and effects, which are kept, made quieter, or removed.
- **Natural Roman Urdu.** "مجھے نہیں معلوم" becomes "mujhe nahi maloom", as people type it, and back again.
- **Translations that keep the meaning.** The best free model is picked for each pair of languages, and a check chooses the candidate closest to the original sentence. Lines that may still drift are listed.
- **Speech under loud music.** Lines spoken over a film's score or effects are written down too, where the usual voice filter drops them.
- **Readable subtitles.** Two balanced lines, breaks where a sentence or a pause ends, and no overlaps, as SRT, WebVTT, ASS, SBV, or LRC. Subtitles in older encodings open too.
- **Long films.** The first lines of a 70-minute film appear in under half a minute, and a project with a thousand lines stays quick to scroll and edit.
- **Fits your PC.** The app measures the graphics card, memory, and processor and picks models that run well on them. A graphics card isn't needed.
- **From a terminal or a script.** `ccgen` does all of this too, with `--json` for programs and an Agent Skill for AI coding agents.

## Voice Studio

Make a voice once and use it wherever you need speech.

- **Record it sentence by sentence.** The app shows a text to read in any of the 13 languages (Urdu in its own script or in Roman letters), in a quick length or a longer one for the best result. It measures the room and checks each sentence as you finish it, so only an unclear one is read again. A file, or a speaker in one of your projects, works too.
- **Hear it before you keep it.** The clone says a sentence that wasn't in the text, beside the recording.
- **Speak anything.** Paste a text on **Voices > Speak**, pick your own voice or a stock voice, and save it as MP3 or WAV. Each sentence is kept, so a change speaks only what it touched.
- **In your scripts.** `ccgen speak` says one line, or a whole file of lines with one sound file for each, with the voice loaded once.
- **On another PC.** Export a voice to one file and import it there. The format is [documented](https://github.com/ShahFaisalGfG/CC-Gen-Ultimate/blob/main/docs/voice-format.md) for other programs.
- **With permission.** Every saved voice needs your confirmation that you may use it. Before a voice leaves the app, through an export or `ccgen speak`, its owner reads a sentence with a one-time code aloud.
- **Marked as synthetic.** Speech in a cloned voice carries an inaudible watermark that a free detector finds. **Settings > Dubbing** turns it off.

## On Linux

- **Two packages:** a `.deb` for Ubuntu, Debian, and Linux Mint, with a menu entry and the `ccgen` command, and an AppImage that runs on other distributions from 2022 or later and updates itself.
- Both do everything on the processor. A package for NVIDIA cards comes later.
- **It feels at home:** notifications and file dialogs are your desktop's own, on KDE Plasma, GNOME, and others.
- [CC-Gen-Ultimate on Linux](https://github.com/ShahFaisalGfG/CC-Gen-Ultimate/blob/main/docs/linux.md) covers installing, updating, and where things are.

## Private by design

- Your media and subtitles never leave the PC. Models download once, the first time each is used.
- The app's own connection is one update check a day, which you can turn off. An update is installed only when the publisher's signature and every checksum match.
- The [privacy policy](https://github.com/ShahFaisalGfG/CC-Gen-Ultimate/blob/main/PRIVACY.md) lists every connection.

## Which file to download

| Your system | File |
|---|---|
| Windows, for you alone (no administrator rights) | `CC-Gen-Ultimate_1.0.0_user_installer.exe` |
| Windows, for everyone on the PC | `CC-Gen-Ultimate_1.0.0_system_installer.exe` |
| Windows, without installing | `CC-Gen-Ultimate_1.0.0_portable.7z` |
| Ubuntu, Debian, Linux Mint | `ccgen_1.0.0_cpu_amd64.deb` |
| Other Linux distributions | `CC-Gen-Ultimate_1.0.0_cpu_x86_64.AppImage` |

- **Older NVIDIA card** (GTX 750 or 900 series, GeForce 940MX): take the file with `_nvidia_legacy` in its name. **Intel Arc or Core Ultra:** the one with `_intel_gpu`. Everyone else takes the names above.
- **Files that come in parts:** GitHub limits a file to 2 GiB, so an installer can come with `-1.bin` and `-2.bin` files. Download them into the same folder and run the `.exe`. A split `.7z.001` opens with 7-Zip.
- `..._patch_installer.exe` and the `update` files are for the in-app updater.

## Good to know

- Voice cloning is slow without a strong graphics card: several minutes for each minute of speech on a 4-core processor. Stock voices are much faster.
- The voice cloning models OmniVoice and XTTS-v2 allow non-commercial use only; the app asks once, and says so again when you speak a text or export a voice. For work you sell, choose ZONOS3-Mini or a stock voice marked **Any use**.
- **Stop** acts at the end of the piece of sound being heard, which can take up to about 20 seconds.
- Loud background music can make a cloned voice less clear.

Found a problem, or missing something? [Open an issue](https://github.com/ShahFaisalGfG/CC-Gen-Ultimate/issues).
