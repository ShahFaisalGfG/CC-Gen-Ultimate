---
name: ccgen
description: Make subtitles from videos and audio, translate them, convert them to another script (Urdu, Hindi, Roman), dub videos in another language, and replace a video's voice, offline on the user's PC, with ccgen, the command line of CC-Gen-Ultimate. Use it when the user asks to transcribe, caption, or subtitle a video or audio file or a folder of them, translate subtitles or speech, transliterate subtitles, dub a video with cloned, saved, or stock voices, keep or remove its background music, change who speaks in it, correct one line of a dub, save a voice to use again, or speak a text or script aloud into an audio file (text to speech, narration, voice-over).
license: MIT
compatibility: Windows 10 or 11 with CC-Gen-Ultimate installed or its portable .7z folder unpacked (ccgen.exe sits beside CC-Gen-Ultimate.exe); elsewhere from source with Python 3.12.
metadata:
  version: "1.0.0"
  homepage: https://github.com/ShahFaisalGfG/CC-Gen-Ultimate
---

# ccgen

`ccgen` does what CC-Gen-Ultimate does, on this PC with no upload: it makes subtitles from speech (Whisper), translates them (OPUS-MT, Hy-MT2, NLLB-200, MADLAD-400, Argos), writes them in another script, and dubs videos with cloned voices (OmniVoice, ZONOS3-Mini, XTTS-v2) or stock voices (Kokoro, Piper), over the original music and effects. Each command takes files and folders (searched with their subfolders), starts from the options saved in the app's Settings, and writes its results beside each file: `talk.srt`, `talk_ur.srt`, `talk_tr_ur_roman.srt`, `talk_dub_es.mp4`.

## Find the command

1. `ccgen --version`: the installers can add it to PATH.
2. Otherwise run it from the install folder:
   - `%LOCALAPPDATA%\Programs\CC-Gen-Ultimate\ccgen.exe` (installed for one user)
   - `%ProgramFiles%\CC-Gen-Ultimate\ccgen.exe` (installed for all users)
   - `ccgen.exe` in the folder unpacked from the portable `.7z`
   - Linux: `/opt/CC-Gen-Ultimate/ccgen` (from the `.deb`), or the AppImage with `cli` first: `./CC-Gen-Ultimate_<version>_cpu_x86_64.AppImage cli --version`
3. From a clone of the repository: `python -m ccgen` (Python 3.12, with `pip install -r requirements.txt`).

A one-file `CC-Gen-Ultimate.exe` built from source has no command line. If none of these is there, tell the user to install CC-Gen-Ultimate from https://github.com/ShahFaisalGfG/CC-Gen-Ultimate/releases.

## Common tasks

Always add `--json` and quote paths.

```powershell
ccgen generate "D:\Videos\talk.mp4" --json
ccgen generate "D:\Videos" --model small --formats srt,vtt --json
ccgen generate "D:\Videos\talk.mp4" --spoken-language ur --json
ccgen translate "D:\Videos\talk.mp4" --to ur --json
ccgen translate "D:\Subs\talk.srt" --subtitle-language en --to es --json
ccgen transliterate "D:\Subs\talk_ur.srt" --to roman --json
ccgen transliterate "D:\Videos\urdu-talk.mp4" --spoken-language ur --to roman --json
ccgen dub "D:\Videos\talk.mp4" --to es --voice stock --json
ccgen dub "D:\Videos\talk.mp4" --subtitle "D:\Videos\talk_es.srt" --to es --voice original --json
ccgen dub "D:\Videos\talk.mp4" --to es --background quieter --audio add --json
ccgen workflow "D:\Videos" --preset "Urdu subtitles" --json
ccgen workflow "D:\Videos\talk.mp4" --steps steps.json --json
```

- A video or audio file given to `translate`, `transliterate`, or `dub` is transcribed first, with the saved Generate model.
- A subtitle's language comes from its name (`talk_en.srt`, `talk.en.srt`); for other names add `--subtitle-language LANG`.
- Results already there are skipped (reported as `skipped`). `--existing replace` writes over them; `--existing keep-both` saves the new ones as `talk (2).srt`.
- A dub replaces the original audio and keeps its music and effects, unless `--audio add` (a second track), `--audio only` (a WAV file), `--background quieter`, or `--background remove` says otherwise.
- `ccgen options --json` lists every language, model, script, voice, and format code; `ccgen hardware --json` shows the GPU and the recommended performance profile; `--profile light|balanced|quality` picks the automatic models for one run.

Every option is in [references/commands.md](references/commands.md).

## Projects: correct, continue, change a voice

`ccgen dub` and the other task commands are for one pass. Use a project when the user will correct the text, give speakers voices, or change the voice in the same language; it is also what the app shows on its Home page. A project keeps its text and every spoken line, so running it again continues a stopped run or redoes only what was changed.

```powershell
ccgen projects new "D:\Videos\talk.mp4" --goal dub --to es --review --json
ccgen projects show ID --json
ccgen projects edit ID --line 4 --text "Hasta mañana" --json
ccgen projects edit ID --speaker 2 --name Marta --voice stock --json
ccgen projects run ID --json
ccgen projects new "D:\Videos\talk.mp4" --goal voice --voice "My voice" --json
```

- `projects new` prints a `project` event with the `id` the other commands take. `ccgen projects list --json` lists every project.
- With `--review` the run stops before anything is spoken and prints a `review` event: show the user the lines, correct what they ask for, then `projects run ID`.
- Lines and speakers are counted from 1. `--text` changes what a line says in the result, `--heard` corrects the original words (the line is translated again), and `--again` speaks a line anew.
- A project keeps the options it was made with. After the user changes the app's settings, `ccgen projects edit ID --current-settings` gives it the models, quality, devices, and speed set now, without touching finished text.
- Goals: `captions`, `translate`, `dub`, `voice` (the same words in another voice), `transliterate`.

## Voices

```powershell
ccgen voices list --language ur --json
ccgen voices sample piper:ur_PK-fasih-medium --json
ccgen voices save "D:\Audio\me.wav" --name "My voice" --permission --json
ccgen voices save --project ID --speaker 1 --name Marta --permission --json
ccgen voices consent "My voice" --json
ccgen voices consent "My voice" --recording "D:\Audio\consent.wav" --json
ccgen voices export "My voice" --out "D:\Backup\me.ccvoice" --json
ccgen voices import "D:\Backup\me.ccvoice" --json
```

A dub's `--voice` takes `original` (clone each speaker), `stock` (the best ready-made voice for the language, a different one for each speaker), a saved voice's name, or a key from `voices list`. Each stock voice says what it may be used for: `any`, `personal`, or `unclear`.

## Speak a text

```powershell
ccgen speak "Good morning, and welcome." --voice "My voice" --out "D:\Audio\welcome.mp3" --json
ccgen speak --text-file "D:\Texts\chapter.txt" --voice stock --to es --out "D:\Audio\chapter.wav" --json
ccgen speak --lines "D:\Texts\lines.json" --voice "My voice" --to ur --output-dir "D:\Audio\lines" --json
```

- For several lines use `--lines`, not one command per line: the voice's model loads once. The file is a text file with one line each, or a JSON list such as `[{"text": "Welcome.", "out": "intro.wav"}, "Second line."]`.
- The `speech` event gives each sentence's `start` and `seconds` in the file. When `unclear` is true, tell the user which sentence to listen to.
- Write Urdu, Hindi, Arabic, and the like in their own script. For Roman Urdu, write it in Urdu script first.
- A file already there is skipped; after a change of text, add `--existing replace`.

## Read the result

With `--json`, stdout carries one JSON object per line and nothing else. Read the `file` events for the files written and the last line, the `done` event, for the outcome:

```json
{"event": "file", "input": "D:\\Videos\\talk.mp4", "path": "D:\\Videos\\talk.srt", "language": "en"}
{"event": "done", "ok": true, "exit_code": 0, "message": "1 done, 1 file written, in 42 s.", "done": 1, "failed": 0, "skipped": 0, "written": 1, "seconds": 41.6}
```

`error` events explain a failed file in plain words with what to do next (`kind` says which: `gpu_memory`, `disk_full`, `network`, `file_missing`, `unreadable_media`, ...). Every event and field is in [references/json-events.md](references/json-events.md).

## Exit status

| Code | Meaning |
|---|---|
| `0` | Every file was done. Files skipped because their results were already there don't count against it. |
| `1` | Some files failed; the others were done. |
| `2` | The input, an option, a model's licence, or a folder can't be used. Nothing ran. |
| `130` | Stopped with Ctrl+C. The file being processed stopped unfinished; run the same command to do it and the rest. |

## Rules for agents

- **Licences.** NLLB-200, OmniVoice, and XTTS-v2 allow non-commercial use only. When a command stops with exit 2 and says to accept a licence, show the user that message, ask whether they accept it, and only if they say yes run the command again with `--accept-terms nllb`, `--accept-terms omnivoice`, or `--accept-terms xtts`. Never accept a licence for the user.
- **Voice cloning.** Only clone voices the user has permission to use. `voices save` needs `--permission`: ask the user whether that person agreed, and add it only if they say yes. `speak` with a saved voice and `voices export` also need the person's spoken consent: `voices consent` shows a sentence, which the person themselves reads aloud. Give the user that sentence and never make the recording with a synthetic voice.
- **Commercial work.** For a dub or speech the user will sell or advertise with, clone voices with `--voices zonos` (ZONOS3-Mini) or use a stock voice whose `use` is `any`. `speak` reports what its speech may be used for in every `speech` event, and `use` says it in plain words: pass that on to the user. ZONOS3-Mini is unclear in Arabic, Chinese, Hindi, Japanese, Korean, and Urdu with a voice recorded in another language: into Hindi and Urdu a free stock voice speaks in its place, and the others come with a warning to pass on. OmniVoice, XTTS-v2, and voices marked `personal` don't allow it.
- **Time and downloads.** A first run downloads its models (Whisper small 466 MB; voice cloning 3.7 GB, or 2 GB for ZONOS3-Mini; separating music 81 MB), and long videos take minutes to hours on a CPU. Run commands in the background or with a long timeout, and don't restart them to "fix" slowness. `ccgen models list --json` shows what is downloaded; `ccgen models download ID` fetches one ahead of time.
- **Folders.** A folder is searched with all its subfolders. Ask before running on a large folder, and prefer `--output-dir` when the user's folders shouldn't get new files.
- **One at a time.** Run one ccgen task at a time; the models share the GPU.
- **Watermark.** Cloned speech carries an inaudible mark that says a computer made it (`dubbing.watermark`). Leave it on unless the user asks to turn it off.
- **Settings.** `ccgen settings set` changes the defaults the app uses too. Change them only when the user asks; use command options for one run.

## The skill itself

```powershell
ccgen skill install
ccgen skill install --agent cursor
ccgen skill show
```

`ccgen skill install` copies this skill into `~/.agents/skills` and `~/.claude/skills`; `--agent NAME` or `--dir FOLDER` choose other folders, and `ccgen skill show` prints it for agents that can't load skills.
