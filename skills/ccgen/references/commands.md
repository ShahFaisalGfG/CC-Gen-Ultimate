# ccgen command reference

```text
ccgen generate|translate|transliterate|dub INPUT... [options]
ccgen workflow INPUT... (--steps FILE | --preset NAME) [options]
ccgen workflow --list
ccgen projects {list,show,new,run,edit,export,delete} [options]
ccgen voices {list,sample,save,consent,export,import,rename,delete} [options]
ccgen models {list,download,delete} [options]
ccgen options [--json]
ccgen hardware [--json]
ccgen settings {list,get,set,reset} [options]
ccgen skill {install,uninstall,path,show} [options]
ccgen --version
```

`INPUT` is a file or a folder; a folder is searched with its subfolders. Options left out take the value saved in the app's Settings. `ccgen options --json` lists every code the options take.

## Every task command

| Option | Default | What it does |
|---|---|---|
| `--json` | | One JSON event per line on stdout (see json-events.md) |
| `--output-dir FOLDER` | beside each file | Where to write the results |
| `--profile light\|balanced\|quality` | the saved one | The performance profile that picks every automatic model |
| `--existing skip\|replace\|keep-both` | `skip` | Results already there: skip the file, write over them, or save the new ones as `name (2).srt` |
| `--accept-terms nllb\|omnivoice\|xtts` | | Accept a model's licence on this PC, after the user agreed (repeatable) |
| `--segments` | | With `--json`, also report each subtitle line as a `segment` event |

## Speech in videos and audio

`generate` takes these; `translate`, `transliterate`, and `dub` take them for the videos and audio they transcribe first.

| Option | What it does |
|---|---|
| `--model auto\|tiny\|base\|small\|medium\|large-v3-turbo\|large-v3` | Whisper model; `auto` follows the profile (light: small, balanced: large-v3-turbo, quality: large-v3) |
| `--spoken-language LANG` | The language spoken, or `auto` to detect it (`generate` also takes `--language`) |
| `--device auto\|cpu\|cuda` | Where Whisper runs |
| `--compute-type auto\|int8\|float16\|float32` | Whisper's number format |
| `--beam-size N` | Search width; higher is slower and steadier |
| `--no-vad` | Transcribe silent parts too |

## Subtitle files

`generate`, `translate`, `transliterate`, and `workflow` take these.

| Option | What it does |
|---|---|
| `--formats LIST` | Comma-separated: `srt`, `vtt`, `lrc`, `ass`, `sbv` |
| `--max-line-length N` | Characters per line, 20 to 80 |
| `--max-lines N` | Lines per subtitle, 1 to 3 |

## generate

Makes subtitles from videos and audio: `talk.mp4` gives `talk.srt`. Subtitle files given to it are skipped.

## translate

| Option | What it does |
|---|---|
| `--to LANG` | Language to translate into: `ar`, `zh`, `en`, `fr`, `de`, `hi`, `ja`, `ko`, `pt`, `ru`, `es`, `tr`, `ur` |
| `--engine auto\|opus_mt\|hymt2\|nllb\|madlad\|argos` | Translation model; `auto` picks one free for any use for each language pair. `nllb` needs `--accept-terms nllb` |
| `--subtitle-language LANG` | The language of subtitle files, when their names (`talk_en.srt`) and text don't tell it |

Writes `talk_ur.srt`. Videos and audio are transcribed first.

## transliterate

| Option | What it does |
|---|---|
| `--from SCRIPT` | The script of the subtitles, or `auto` to take it from their language (without it, the saved one, or `auto` when that is the `--to` script): `roman`, `ur`, `hi`, `bn`, `gu`, `pa`, `ta`, `te`, `kn`, `ml`, `or`, `si`, `th`, `my` |
| `--to SCRIPT` | The script to write in |
| `--engine auto\|rule\|neural` | `rule` is fast, and closest to how people write Urdu and Roman Urdu; `neural` is for Hindi or Punjabi to Urdu, slower, with a download |
| `--subtitle-language LANG` | The language of subtitle files, when their names and text don't tell it (used with `--from auto`) |

Writes `talk_tr_ur_roman.srt`. Speech is transcribed in its own script and converted from it; when it is already in the `--to` script, it is converted to the `--from` script instead.

## dub

| Option | What it does |
|---|---|
| `--to LANG` | The language to speak, or `auto` for the language of the text |
| `--subtitle FILE` | Speak this subtitle file (with one video or audio file) |
| `--reference FILE` | A recording of the voice to clone, for a subtitle file on its own |
| `--subtitle-language LANG` | The language of subtitle files, when their names and text don't tell it |
| `--wav` | The same as `--audio only` |
| `--default-track` | With `--audio add`: make the dub the video's default audio track |

A video alone is transcribed, translated into `--to`, and spoken: `talk_dub_es.mp4`. The file keeps its format where that format can hold the result, and becomes `.mkv` where it can't (`.mka` for an audio file with `--audio add`). A subtitle beside its video (`talk.mp4` and `talk_es.srt`, both given) is spoken instead of a transcript. A subtitle on its own becomes `talk_dub_es.wav`.

### Voices and sound

`dub`, `projects new`, and `projects edit` take these.

| Option | What it does |
|---|---|
| `--voice original\|stock\|NAME\|KEY` | `original` clones each speaker; `stock` picks the best ready-made voice for the language, a different one for each speaker; `NAME` is a voice the user saved; `KEY` is a stock voice such as `piper:ur_PK-fasih-medium` (`ccgen voices list`) |
| `--voices auto\|omnivoice\|zonos\|xtts\|kokoro\|piper` | The engine: `omnivoice` and `xtts` clone voices (non-commercial licences); `zonos` clones them for any use, but not clearly from another language into Arabic, Chinese, Hindi, Japanese, Korean, or Urdu; `kokoro` and `piper` are stock voices; `auto` clones with OmniVoice, in its fast mode except on the quality profile |
| `--background keep\|quieter\|remove` | The music and effects behind the original voices |
| `--audio replace\|add\|only` | Replace the original audio, add the dub as a second track, or write only a WAV file |
| `--speakers auto\|single` | Tell the speakers apart, or use one voice for everyone |
| `--max-speakers N` | Most speakers to tell apart, 1 to 6 |
| `--max-speedup X` | Fastest speech allowed to fit a line's time, 1.0 to 2.0 |
| `--quality auto\|full\|fast` | How carefully OmniVoice refines each line |
| `--cpu` | Never use the GPU for the voices |

## workflow

| Option | What it does |
|---|---|
| `--steps FILE` | A JSON list of steps (below) |
| `--preset NAME` | A workflow saved on the app's Workflow page |
| `--list` | List the saved workflows and stop |
| `--subtitle-language LANG` | The language of subtitle files, when their names and text don't tell it |

A step is an object with `kind` (`generate`, `translate`, `transliterate`, or `dub`), the options of that task (the field names are those of `ccgen settings list` without the section, such as `target_lang`, `engine`, `target_scheme`, `mode`), and `input`: `"source"` for the queued file or `"step:N"` for the text of step N (counted from 0). Steps write their subtitles unless `"write_output": false`.

```json
[
  {"kind": "generate"},
  {"kind": "translate", "input": "step:0", "target_lang": "ur"},
  {"kind": "dub", "input": "step:1", "language": "ur", "mode": "piper"}
]
```

## projects

A project is what the app shows on its Home page: one file with its goal, text, speakers, and spoken lines. Lines and speakers are counted from 1.

| Command | What it does |
|---|---|
| `ccgen projects list` | Every project with its id, goal, and status (`new`, `queued`, `running`, `review`, `done`, `failed`, `stopped`), the one changed last first |
| `ccgen projects show ID` | A project's options, speakers, lines, and finished files |
| `ccgen projects new INPUT... --goal GOAL` | Make a project of each file and run it. `GOAL` is `captions`, `translate`, `dub`, `voice` (the same words in another voice), or `transliterate` |
| `ccgen projects run ID...` | Start projects, continue stopped ones, speak checked text, or apply edits |
| `ccgen projects edit ID` | Change a line, a speaker, or an option; `projects run` applies it |
| `ccgen projects export ID` | Write its lines as subtitle files beside the original (`--formats LIST`; `--original` for the original words) |
| `ccgen projects delete ID...` | Delete projects; their videos and finished files stay |

`projects new` also takes:

| Option | What it does |
|---|---|
| `--to CODE` | The language to translate or dub into, or the script to transliterate into |
| `--from SCRIPT` | With the goal `transliterate`: the script the text is in now (default `auto`, which looks at the text) |
| `--review`, `--no-review` | Stop before speaking, so the text can be checked first |
| `--name NAME` | What to call the project (the file's name otherwise) |
| `--no-run` | Only make it |
| `--subtitle FILE` | Use this subtitle's text, with one video or audio file |
| `--output-dir`, `--profile`, `--accept-terms`, `--segments`, and the speech, subtitle, voice, and sound options | As for the task commands |

`projects edit` takes the voice and sound options, `--to`, `--from`, `--review`, `--name`, and:

| Option | What it does |
|---|---|
| `--line N --text TEXT` | What line N says in the result |
| `--line N --heard TEXT` | Correct the original words of line N; it is translated again |
| `--line N --speaker N` | Who says line N |
| `--line N --again` | Speak line N anew |
| `--speaker N --name NAME` | Rename a speaker |
| `--speaker N --voice VOICE` | Give a speaker a voice; `auto` goes back to the project's |
| `--current-settings` | Take the models, quality, devices, and speed the settings have now; finished text stays |

A project that is running, here or in the app, can't be edited, run, or deleted until that run ends.

## voices

| Command | What it does |
|---|---|
| `ccgen voices list [--language LANG] [--saved]` | The voices the user saved and the stock voices, each with its key; a stock voice's `use` is `any`, `personal`, or `unclear` |
| `ccgen voices sample VOICE` | Write a stock voice's sample, or name a saved voice's recording |
| `ccgen voices save RECORDING --name NAME --permission` | Save a voice from an audio or video file where a person speaks for 3 seconds or longer; of several people, the one who speaks most |
| `ccgen voices save --project ID --speaker N --name NAME --permission` | Save a voice from a speaker of a project |
| `ccgen voices rename VOICE NAME` | Give a saved voice another name |
| `ccgen voices consent VOICE [--language LANG]` | Show the sentence the person has to read aloud before their voice can be exported or used by `ccgen speak`. It ends with a one-time code. `--language` shows it in a language the person reads |
| `ccgen voices consent VOICE --recording FILE` | Check their recording of it: the words, the code, and that it is the same person. A recording that isn't good gives an `error` that says what to do |
| `ccgen voices export VOICE --out FILE [--replace]` | Save one voice, with its recording, words, and consent, as a `.ccvoice` file |
| `ccgen voices import FILE...` | Add the voices in `.ccvoice` files; one that is already there or damaged is reported and the others are added |
| `ccgen voices delete VOICE...` | Delete saved voices and their recordings |

`--permission` says the person agreed to their voice being used; ask the user first. Dubs and projects need no more than that; `voices export` and `speak` also need the spoken consent.

## speak

`ccgen speak "TEXT" --out FILE` speaks a text with any voice, as the app's **Voices > Speak** page does: a sentence at a time, with a pause after each. Cloned sentences are heard back and repeated when garbled.

| Option | What it does |
|---|---|
| `TEXT` | The text, in quotes |
| `--text-file FILE` | Speak the whole text of this file instead; a line break ends a paragraph |
| `--lines FILE` | Speak every line into a file of its own, with the voice's model loaded once: a text file with one line each, or a JSON list of texts or `{"text": "...", "out": "name.wav"}`. `-` reads lines from standard input as they come, each a text or such an object, until it is closed, so another program can keep the voice loaded; it needs `--to` with `stock` |
| `--out FILE` | The WAV or MP3 file to write (with a text or `--text-file`) |
| `--output-dir FOLDER` | With `--lines`: where the files go; they are called `001.wav`, `002.wav`, ... unless the JSON names them |
| `--format wav\|mp3` | With `--lines`: the format of files without an extension (default: `wav`) |
| `--voice VOICE` | A saved voice's name (one with consent, see `voices consent`), a key from `voices list`, or `stock`, the language's best ready-made voice (default: `stock`) |
| `--to LANG` | The language to speak (default: the voice's own, or for `stock` the text's) |
| `--voices auto\|omnivoice\|zonos\|xtts` | What speaks with a saved voice: `zonos` for any use, the others for non-commercial use (default: the saved setting) |
| `--quality full\|fast\|auto`, `--cpu`, `--profile`, `--existing`, `--accept-terms` | As for `dub` |

Stock voices speak every language but Japanese and Chinese; a saved voice speaks all 13. Urdu, Hindi, and the other languages with a script of their own must be written in it: Latin letters come out wrong, and a `warning` says so.

## models

| Command | What it does |
|---|---|
| `ccgen models list [--category whisper\|translation\|transliteration\|voices] [--downloaded]` | Every model with its id, size, and whether it is downloaded |
| `ccgen models download ID...` | Download models ahead of time, such as `whisper:small` or `voices:kokoro` (the free space is checked first) |
| `ccgen models delete ID...` | Delete downloaded models |

Each takes `--json`.

## options, hardware

`ccgen options` lists the codes every option takes (languages, Whisper models, translation models, scripts, dubbing modes and qualities, voices, devices, formats, profiles, licences). `ccgen hardware` shows the GPU, memory, CPU cores, the profile recommended for them, and the saved profile. Both take `--json`.

## settings

| Command | What it does |
|---|---|
| `ccgen settings list` | Every setting, by its dot-separated key |
| `ccgen settings get KEY` | One setting, such as `translation.target_lang` |
| `ccgen settings set KEY VALUE` | Change one setting; the value is checked against the choices it takes. `auto` sets the spoken language to detection |
| `ccgen settings reset --yes` | Put every setting back to its default (without `--yes` it asks on a terminal, and refuses elsewhere) |

Each takes `--json`. Licences can't be set here; they are accepted with `--accept-terms` on a task.

## The skill command

| Command | What it does |
|---|---|
| `ccgen skill install` | Copy this skill into `~/.agents/skills/ccgen` and `~/.claude/skills/ccgen` |
| `ccgen skill install --agent AGENT` | Into one agent's own folder (repeatable): `agents`, `amp`, `augment`, `claude`, `codex`, `continue`, `copilot`, `cursor`, `droid`, `gemini`, `goose`, `junie`, `kilo`, `kiro`, `opencode`, `openhands`, `qwen`, `roo`, `trae`, `windsurf` |
| `ccgen skill install --dir FOLDER` | Into a skills folder of your own (the skill goes in `FOLDER\ccgen`) |
| `ccgen skill uninstall` | Remove it again (same `--agent` and `--dir` choices) |
| `ccgen skill path` | List the folders it goes in and whether it is there |
| `ccgen skill show` | Print the skill and its references |

Each takes `--json`.

## Examples

```powershell
ccgen generate "D:\Lectures" --model large-v3-turbo --formats srt,vtt --output-dir "D:\Subtitles" --json
ccgen translate "D:\Subs\talk_en.srt" --to ur --engine nllb --accept-terms nllb --json
ccgen transliterate "D:\Subs\song_hi.srt" --from auto --to ur --engine neural --json
ccgen dub "D:\Videos\talk.mp4" --to ur --voice piper:ur_PK-fasih-medium --background quieter --json
ccgen dub "D:\Subs\intro_en.srt" --reference "D:\Audio\my-voice.wav" --voices xtts --json
ccgen workflow --list --json
ccgen projects new "D:\Videos\talk.mp4" --goal voice --voice "My voice" --name "Talk, my voice" --json
ccgen projects edit ID --line 3 --speaker 2 --text "See you tomorrow" --json
ccgen projects export ID --formats srt,vtt --original --json
ccgen voices rename "My voice" "Narrator" --json
ccgen models download whisper:small --json
ccgen settings set transcription.language auto
```
