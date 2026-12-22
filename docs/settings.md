# Settings

This page lists every section of **Preferences**, every setting with its key and default, and where CC-Gen-Ultimate keeps its settings, logs, voices, and models.

[Back to the README](../readme.md)

## Preferences

| Section | Contents |
|---|---|
| **General** | Theme: System / Light / Dark |
| **Performance** | This PC's hardware (with **Detect again**), **Keep the PC responsive** (on by default: models on the processor leave one thread free for Windows), the performance profile, what each feature uses on it (or, on Custom, a picker for each model and the voice cloning quality), and **Use Automatic for every model** |
| **Transcription** | Default model and spoken language, compute device (Automatic / CPU / NVIDIA GPU), skip silence and music (voice activity filter) |
| **Translation** | Translation model, default source language for new Workflow translate steps (or detect from each file), and target language (also the Dub tab's starting language) |
| **Transliteration** | Default source script (or Automatic, from each subtitle's language), target script, and engine (rule/neural) |
| **Dubbing** | Default voices, speakers, fastest speech, how the dub is saved, whether it plays by default, and the device it runs on |
| **Subtitles** | Default formats, characters per line, lines per subtitle, default save folder |
| **Updates** | Check for updates once a day, install them automatically when the app closes (both on by default), update on metered connections (off by default), and when the last check ran. One button takes each step: **Check for updates**, **Update to** the new version, **Cancel download**, and **Restart to install** |
| **Logs** | Logging on/off, log detail (warnings and errors / everything), open or clear the log files |

## Where Settings Are Stored

Each change is saved as you make it; **Close** or **Esc** closes the window. All settings persist to `%APPDATA%\CC-Gen-Ultimate\settings.json` and apply to every tab and new workflow step automatically; changes you make on a tab stay in place for that session. Logs are written to `%APPDATA%\CC-Gen-Ultimate\logs`. Piper and Kokoro voices are stored in `%LOCALAPPDATA%\CC-Gen-Ultimate\voices` and translation models in `%LOCALAPPDATA%\CC-Gen-Ultimate\translation`; the other models live in the Hugging Face and Argos caches in your user folder.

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

On the Custom profile, the model pickers on the Performance page set `model.name`, `translation.engine`, `transliteration.engine`, `dubbing.mode`, and `dubbing.quality`.

### Transcription

| Key | Default | Values | In the app |
|---|---|---|---|
| `model.name` | `auto` | `auto`, `tiny`, `base`, `small`, `medium`, `large-v3-turbo`, `large-v3` | Default model (`auto` follows the profile) |
| `transcription.language` | empty (auto-detect) | a language code such as `en` or `ur`; `auto` or empty to detect it | Default spoken language |
| `model.device` | `auto` | `auto`, `cpu`, `cuda` | Compute device (Automatic / CPU / NVIDIA GPU) |
| `transcription.vad_filter` | `true` | `true`, `false` | Skip silence and music (voice activity filter) |
| `model.compute_type` | `auto` | `auto`, `int8`, `float16`, `float32` | Not in Preferences; Whisper's number format (`--compute-type` on the command line) |
| `transcription.beam_size` | `5` | a whole number | Not in Preferences; Whisper's search width (`--beam-size`) |
| `transcription.word_timestamps` | `true` | `true`, `false` | Not in Preferences; word timings used to lay out subtitles |

### Translation

| Key | Default | Values | In the app |
|---|---|---|---|
| `translation.engine` | `auto` | `auto`, `opus_mt`, `hymt2`, `nllb`, `madlad`, `argos` | Translation model |
| `translation.source_lang` | `auto` | `auto` (detect from each file) or a language code | Source language for new Workflow translate steps |
| `translation.target_lang` | `en` | a language code | Target language, also the Dub tab's starting language |
| `translation.nllb_terms_accepted` | `false` | set when you accept NLLB-200's licence | NLLB-200 licence notice |

### Transliteration

| Key | Default | Values | In the app |
|---|---|---|---|
| `transliteration.source` | `roman` | `auto` (from each subtitle's language) or a script code: `roman`, `ur`, `hi`, `bn`, `gu`, `pa`, `ta`, `te`, `kn`, `ml`, `or`, `si`, `th`, `my` | Default source script |
| `transliteration.target` | `ur` | a script code | Target script |
| `transliteration.engine` | `auto` | `auto`, `rule`, `neural` | Engine |

### Dubbing

| Key | Default | Values | In the app |
|---|---|---|---|
| `dubbing.mode` | `auto` | `auto`, `omnivoice`, `xtts`, `kokoro`, `piper` | Default voices |
| `dubbing.speakers` | `auto` | `auto` (detect each speaker), `single` (one voice for everyone) | Speakers |
| `dubbing.max_speedup` | `1.35` | `1.0` to `2.0` | Fastest speech |
| `dubbing.output` | `track` | `track` (a new audio track), `wav` (a separate WAV file) | How the dub is saved |
| `dubbing.default_track` | `false` | `true`, `false` | **Play the dub by default** |
| `dubbing.device` | `auto` | `auto` (best device), `cpu` | Run on |
| `dubbing.quality` | `auto` | `auto`, `full`, `fast` | Voice cloning quality (Custom profile) |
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
