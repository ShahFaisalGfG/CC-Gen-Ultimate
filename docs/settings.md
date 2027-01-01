# Settings

This page lists every section of **Settings**, every setting with its key and default, and where CC-Gen-Ultimate keeps its settings, projects, voices, models, and logs.

[Back to the README](../readme.md)

## Sections

| Section | Contents |
|---|---|
| **General** | App theme; what new projects start from: spoken language, language to translate into, script to transliterate into, and the folder to save to |
| **Dubbing** | Replace the original audio, add a second track, or save only the audio; whether the dub plays by default; music and effects; speakers; fastest speech |
| **Subtitles** | Formats, characters per line, lines per subtitle |
| **Performance** | This PC's hardware (with **Detect again**), **Keep the PC responsive** (on by default: models on the processor leave one thread free for everything else), the performance profile, and what each feature uses on it |
| **Advanced** | The model for captions, translation, transliteration, and speech; voice cloning quality; where captions and speech run; **Skip silence and music**; and **Open Workflow**, with the languages and scripts its new steps start from |
| **Updates** | Check for updates once a day, install them automatically when the app closes (both on by default), update on metered connections (off by default), and when the last check ran. One button takes each step: **Check for updates**, **Update to** the new version, **Cancel download**, and **Restart to install** |
| **Logs** | What to log (nothing, warnings and errors, or everything), and buttons to open or clear the log files |

Each change is saved as you make it and applies to new projects; a project keeps the options it was made with. Change its language, voice, and sound in the project itself; **Use current settings** there takes the models, quality, devices, and speed that Settings has now, and leaves finished text as it is.

## Where Everything Is Stored

| What | Where |
|---|---|
| Settings and saved workflows | `%APPDATA%\CC-Gen-Ultimate` (`settings.json`, `workflows.json`) |
| Logs | `%APPDATA%\CC-Gen-Ultimate\logs` |
| Projects and the queue | `%LOCALAPPDATA%\CC-Gen-Ultimate\projects` |
| Voices you saved, with their recordings | `%LOCALAPPDATA%\CC-Gen-Ultimate\my-voices` |
| The text on **Voices > Speak**, and its speech | `%LOCALAPPDATA%\CC-Gen-Ultimate\speaking` |
| Stock voices and their samples | `%LOCALAPPDATA%\CC-Gen-Ultimate\voices` and `voice-samples` |
| Translation models | `%LOCALAPPDATA%\CC-Gen-Ultimate\translation` |
| Every other model | The Hugging Face and Argos caches in your user folder, which other programs can share |

On Linux, `%APPDATA%\CC-Gen-Ultimate` is `~/.config/CC-Gen-Ultimate` and `%LOCALAPPDATA%\CC-Gen-Ultimate` is `~/.local/share/CC-Gen-Ultimate`; see [CC-Gen-Ultimate on Linux](linux.md#where-things-are).

## Every Setting

Each setting has a dot-separated key. `ccgen settings list` shows them all with their values, `ccgen settings set KEY VALUE` changes one (checked against the choices it takes), and `ccgen settings reset --yes` puts every setting back to its default; see [the settings commands](../skills/ccgen/references/commands.md#settings). Model licences can't be set this way: accept them in the app's licence notice or with `--accept-terms` on a `ccgen` task.

### General

| Key | Default | Values | In the app |
|---|---|---|---|
| `ui.theme` | `system` | `system`, `light`, `dark` | Theme |

### Performance

| Key | Default | Values | In the app |
|---|---|---|---|
| `performance.profile` | empty until the hardware is detected, then the recommended profile | `light`, `balanced`, `quality`, `custom` | Performance profile |
| `performance.keep_responsive` | `true` | `true`, `false` | **Keep the PC responsive** |
| `performance.recommended` | empty | written by the app | The profile recommended for this PC |
| `performance.hardware` | empty | written by the app | The hardware the recommendation is based on |
| `performance.hardware_id` | empty | written by the app | A fingerprint that tells when the hardware changed |

The model pickers under **Advanced** set `model.name`, `translation.engine`, `transliteration.engine`, `dubbing.mode`, and `dubbing.quality`.

### Transcription

| Key | Default | Values | In the app |
|---|---|---|---|
| `model.name` | `auto` | `auto`, `tiny`, `base`, `small`, `medium`, `large-v3-turbo`, `large-v3` | Captions (`auto` follows the profile) |
| `transcription.language` | empty (auto-detect) | a language code such as `en` or `ur`; `auto` or empty to detect it | Spoken language |
| `model.device` | `auto` | `auto`, `cpu`, `cuda` | Captions run on (Automatic / CPU / NVIDIA GPU) |
| `transcription.vad_filter` | `true` | `true`, `false` | Skip silence and music (voice activity filter). Speech under loud music is still heard |
| `model.compute_type` | `auto` | `auto`, `int8`, `float16`, `float32` | Not in Settings; Whisper's number format (`--compute-type` on the command line) |
| `transcription.beam_size` | `5` | a whole number | Not in Settings; Whisper's search width (`--beam-size`) |
| `transcription.word_timestamps` | `true` | `true`, `false` | Not in Settings; word timings used to lay out subtitles |

### Translation

| Key | Default | Values | In the app |
|---|---|---|---|
| `translation.engine` | `auto` | `auto`, `opus_mt`, `hymt2`, `nllb`, `madlad`, `argos` | Translation |
| `translation.source_lang` | `auto` | `auto` (detect from each file) or a language code | Translate from, for new Workflow steps |
| `translation.target_lang` | `en` | a language code | Translate into, for new translations and dubs |
| `translation.nllb_terms_accepted` | `false` | set when you accept NLLB-200's licence | NLLB-200 licence notice |

### Transliteration

| Key | Default | Values | In the app |
|---|---|---|---|
| `transliteration.source` | `roman` | `auto` (from each subtitle's language) or a script code: `roman`, `ur`, `hi`, `bn`, `gu`, `pa`, `ta`, `te`, `kn`, `ml`, `or`, `si`, `th`, `my` | Transliterate from, for new Workflow steps |
| `transliteration.target` | `ur` | a script code | Transliterate into |
| `transliteration.engine` | `auto` | `auto`, `rule`, `neural` | Transliteration |

### Dubbing

| Key | Default | Values | In the app |
|---|---|---|---|
| `dubbing.mode` | `auto` | `auto`, `omnivoice`, `zonos`, `xtts`, `kokoro`, `piper` | Speech |
| `dubbing.speakers` | `auto` | `auto` (detect each speaker), `single` (one voice for everyone) | Speakers |
| `dubbing.max_speedup` | `1.35` | `1.0` to `2.0` | Fastest speech |
| `dubbing.output` | `replace` | `replace` (the original audio), `track` (a second audio track), `wav` (a separate WAV file) | Audio |
| `dubbing.background` | `keep` | `keep`, `quieter`, `remove` | Music and effects |
| `dubbing.default_track` | `false` | `true`, `false` | **Play the dub by default** |
| `dubbing.watermark` | `true` | `true`, `false` | **Watermark cloned voices** |
| `dubbing.device` | `auto` | `auto` (best device), `cpu` | Speech runs on |
| `dubbing.quality` | `auto` | `auto`, `full`, `fast` | Voice cloning quality |
| `dubbing.xtts_terms_accepted` | `false` | set when you accept XTTS-v2's licence | XTTS-v2 licence notice |
| `dubbing.omnivoice_terms_accepted` | `false` | set when you accept OmniVoice's licence | OmniVoice licence notice |

### Subtitles

| Key | Default | Values | In the app |
|---|---|---|---|
| `output.srt` | `true` | `true`, `false` | SRT format |
| `output.vtt` | `false` | `true`, `false` | WebVTT format |
| `output.ass` | `false` | `true`, `false` | ASS format |
| `output.sbv` | `false` | `true`, `false` | SBV (YouTube) format |
| `output.lrc` | `false` | `true`, `false` | LRC format |
| `output.max_line_length` | `42` | `20` to `80` | Characters per line |
| `output.max_lines` | `2` | `1` to `3` | Lines per subtitle |
| `output.directory` | empty (next to each source file) | a folder | Default save folder |

### Updates

| Key | Default | Values | In the app |
|---|---|---|---|
| `updates.auto_check` | `true` | `true`, `false` | Check for updates once a day |
| `updates.auto_install` | `true` | `true`, `false` | Install them automatically when the app closes |
| `updates.allow_metered` | `false` | `true`, `false` | **Update on metered connections** |

### Logs

| Key | Default | Values | In the app |
|---|---|---|---|
| `logging.enable_logs` | `true` | `true`, `false` | Logging on/off |
| `logging.log_level` | `critical` | `critical` (warnings and errors), `all` (everything) | Log detail |
