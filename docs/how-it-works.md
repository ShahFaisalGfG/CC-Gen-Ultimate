# How It Works

This page covers what CC-Gen-Ultimate does with a file: the steps each tab runs, the performance profiles that pick a model for every feature, and every Whisper model, language, translation model, transliteration engine, and dubbing voice the app uses.

[Back to the README](../readme.md)

## Pipeline

Every tab runs one task, transcribing a video or audio file first when its task needs text; the Workflow tab runs several in the order you set, passing text from step to step in memory:

```
Generate       video/audio ─► decode (PyAV) ─► transcribe (faster-whisper) ─► readable cues ─► video.srt
Translate      subtitles or transcript ─► translate whole sentences (best model for the pair + meaning check) ─► video_<lang>.srt
Transliterate  subtitles or transcript ─► convert script (rule or neural engine) ─► video_tr_<source>_<target>.srt
Dub            video (transcribed, translated) or subtitles ─► find speakers ─► speak each sentence at its time, hear it back ─► video_dub_<lang>.mkv
```

## Performance Profiles

Every model picker offers **Automatic**, which follows the performance profile under **Preferences > Performance**. The first time the app starts on a PC it measures the GPU, memory, and processor, chooses a profile, and says so; it measures again on every start and follows hardware changes unless you picked a profile yourself.

| Profile | Recommended for | Subtitles | Translation | Transliteration | Dubbing |
|---|---|---|---|---|---|
| **Maximum quality** | NVIDIA GPU with 8 GB or more | Whisper large-v3 | Best free model for each pair | Neural where available | OmniVoice, full quality |
| **Balanced** | GPU with 4-8 GB, or 8+ CPU cores and 16 GB RAM | Whisper large-v3-turbo | Best free model for each pair | Neural where available | OmniVoice, fast mode |
| **Light** | Any other PC | Whisper small | Best free model for each pair | Rule-based | OmniVoice, fast mode |

Choosing a specific model on any tab or in Preferences overrides the profile for that feature only, and the Performance page marks it as chosen by hand. The **Custom** profile puts every choice on the Performance page: the model for subtitle generation, translation, transliteration, and dubbing, and the **Voice cloning quality** (full quality or fast mode). Its Automatic choices follow the profile recommended for this PC, and it is kept when the hardware changes. **Use Automatic for every model** hands every choice back to the profile. The choices come from the quality benchmark in [`scripts/eval`](../scripts/eval/README.md), which scores each model on professional reference translations (FLORES-200) and on native speakers (FLEURS) in every supported language.

## Whisper Model Sizes

| Model | Size | Speed (CPU) | Quality |
|-------|------|-------------|---------|
| tiny | 75 MB | Fastest | Basic |
| base | 145 MB | Fast | Good for clear speech |
| small | 466 MB | Moderate | Good - Automatic on the Light profile |
| medium | 1.5 GB | Slow | High |
| large-v3-turbo | 1.6 GB | Moderate | Near-best - Automatic on the Balanced profile |
| large-v3 | 3.0 GB | Very slow | Best - Automatic on the Maximum quality profile |

## Supported Languages & Scripts

| Stage | Options |
|---|---|
| **Transcription** | Auto-detect, Arabic, Chinese, English, French, German, Hindi, Japanese, Korean, Portuguese, Russian, Spanish, Turkish, Urdu |
| **Translation targets** | Arabic, Chinese, English, French, German, Hindi, Japanese, Korean, Portuguese, Russian, Spanish, Turkish, Urdu |
| **Dubbing** | Arabic, Chinese, English, French, German, Hindi, Japanese, Korean, Portuguese, Russian, Spanish, Turkish, Urdu (see [Dubbing Voices](#dubbing-voices) for which voices speak each) |
| **Transliteration scripts** | Roman/Latin, Urdu (Nastaliq), Hindi (Devanagari), Bengali, Gujarati, Punjabi (Gurmukhi), Tamil, Telugu, Kannada, Malayalam, Odia, Sinhala, Thai, Burmese |

## Translation Models

Choose the model under **Preferences > Translation** (or per session on the Translate tab). Every model is free and runs offline on CTranslate2 - 8-bit on the CPU, or on an NVIDIA GPU when one works.

| Model | Quality | Speed (CPU) | Download | Licence |
|---|---|---|---|---|
| **Automatic** *(default, recommended)* | The best free model for each language pair: OPUS-MT, with Hy-MT2 into Japanese, Korean, and Chinese and from Japanese and Korean | As below | As below | Free for any use |
| **OPUS-MT** | Accurate; keeps names and technical terms such as GitHub | Fast (about half a second per sentence) | 300-900 MB per direction, stored at a quarter of that | Apache-2.0 / CC-BY-4.0 |
| **NLLB-200 1.3B** | Equally faithful, strongest from Urdu into English; every pair directly | About 2x slower | 1.3 GB once | CC-BY-NC-4.0 (non-commercial use; asks once for your agreement) |
| **Hy-MT2 1.8B** | Most accurate into Japanese, Korean, and Chinese and from Japanese and Korean; keeps names and technical terms; every pair directly | A few seconds per sentence | 1.1 GB once | Apache-2.0 |
| **MADLAD-400 3B** | Good; every pair directly | Slow without an NVIDIA GPU (several seconds per sentence) | 2.8 GB once | Apache-2.0 |
| **Argos Translate (light)** | Rougher; can mistranslate terms | Fast | About 100 MB per direction | MIT / CC-BY |

- **Through English** - OPUS-MT and Argos have one model per direction to or from English; other pairs (for example Urdu to French) are translated through English. OPUS-MT has no Japanese, Korean, or Chinese target and no usable Korean model, and translates Japanese less accurately, so Automatic uses Hy-MT2 there. From Chinese, OPUS-MT kept the meaning better.
- **For dubbing** - when a workflow dubs a translation, the meaning check also prefers, among nearly equally faithful candidates, the one that takes about as long to say as the original line, so the dub needs less speeding up.
- **Meaning check** - always on. The last step produces several candidate translations, and a small multilingual model (120 MB) keeps the one whose meaning stays closest to the original sentence, preferring candidates that keep names and technical terms. Lines that may still drift are listed in a note on the file so you can review them. It catches invented or dropped content; a single mistranslated word inside an otherwise faithful sentence is up to the model itself.

## Transliteration Engines

Urdu's Arabic-derived script doesn't romanize the way a purely academic transliteration scheme assumes - "کیا حال ہے پیارے؟" should read as **"kya haal hai piyare?"**, not a string of diacritics. CC-Gen-Ultimate ships two engines so you can pick the right trade-off:

| Engine | Speed | Download | Best For |
|---|:---:|---|---|
| **Automatic** *(default)* | Follows the profile | As below | Neural where a model exists, except on the Light profile |
| **Rule-based** | Fast | None - built in | Offline-first use, older PCs, instant results |
| **Neural** | Slower | ~50 MB - 2 GB on first use, per direction | Higher-quality, more natural output |

> **Note:** the neural engine's Hindi→Urdu model is distributed under an unclear license (its upstream repository ships an empty `LICENSE` file). It's included because it's currently the only option for that direction, but if you have licensing concerns, stick to the rule-based engine - it's fully open-source (0BSD) and available offline by default.

## Dubbing Voices

The Dub tab (and Dub workflow steps) offers these voices:

| Voices | Sounds like | Speed | Download | Languages |
|---|---|---|---|---|
| **Automatic** *(default)* | Each original speaker, through OmniVoice | Follows the profile | As below | All |
| **Voice cloning (OmniVoice)** | Each original speaker, with native pronunciation | Best with an NVIDIA GPU; on a CPU, several minutes per minute of speech in fast mode | 3.7 GB once | All, including Urdu |
| **Voice cloning (XTTS-v2)** | Each original speaker | Slow without a GPU | 1.9 GB once | All except Urdu |
| **Natural voices (Kokoro)** | Natural stock voices | Fast on any computer | 350 MB once | English, Spanish, French, Hindi, Portuguese |
| **Light voices (Piper)** | Clear but more synthetic stock voices | Fast | About 60 MB per voice | All except Japanese and Chinese, including Urdu |

Japanese and Chinese are dubbed with voice cloning only: their stock voices need pronunciation dictionaries the app doesn't include, and without them they can't read kanji or hanzi.

- **Speakers** - voice cloning listens to the original audio, tells the speakers apart, and gives each one their own cloned voice. Choose **One voice for everyone** to skip that.
- **Timing** - speech is spoken a sentence at a time, so a sentence split over several subtitles is said once, with natural intonation, in the time of all of them. Each sentence starts exactly when its first subtitle does. A sentence that doesn't fit before the next one is spoken faster, up to the **Fastest speech** limit (1.35x by default); if it is still too long, it may run up to a second into the next sentence's time, which then starts a little later. Only beyond that, or past the end of the video, is it cut short, with a note on the file. OmniVoice knows how long a line will take before speaking it, so it speaks the line at the right speed in one pass; XTTS-v2 reuses the work already done for a line, so speeding it up costs a fraction of speaking it again.
- **Devices** - with **Run on: Automatic**, Kokoro and Piper voices time a short sample on each GPU and the CPU and use the fastest (small voices often run faster on the CPU than on integrated graphics). The choice is kept until the app closes, so later jobs start sooner. A strong NVIDIA GPU (GTX 16 series or newer with 8 GB or more) runs OmniVoice straight away; any other GPU is timed against the CPU on a short line, and the faster one is kept. On a GPU with too little memory for the whole model, only the part that does most of the work moves to the GPU. XTTS-v2 uses the first GPU that loads it. Speech recognition and translation time an older NVIDIA GPU that can only run them at full precision against the CPU in the same way. A GPU that fails on a line hands the rest of the job to the CPU.
- **Fast mode** - OmniVoice refines each line in 32 steps on the Maximum quality profile and in 8 on the others, unless the Custom profile sets the voice cloning quality. The benchmark measured the same intelligibility and speaker similarity in Urdu at a quarter of the time.
- **Line check** - cloned voices are sampled, so now and then a line comes out garbled or keeps talking past its text. Every cloned line is transcribed back with Whisper; one that doesn't match its text is spoken again (up to twice) and the best take is kept. Lines still unclear afterwards are listed in a note on the file.
- **Fallback** - if the chosen voices can't speak a language (XTTS-v2 has no Urdu, for example), the first stock voice that can is used and the file shows a note saying so.
- **Result** - the dub is added as a new audio track in a copy of the video (`movie_dub_es.mkv`), tagged with its language and kept beside the original track; turn on **Play the dub by default** to make players start with it. A subtitle file on its own becomes a WAV file.
- **Licence** - OmniVoice's model is released under a Creative Commons Attribution-NonCommercial licence and XTTS-v2 under the [Coqui Public Model License](https://coqui.ai/cpml); both allow non-commercial use of the model and the audio it creates. The app asks you to accept each one once before its first use. Kokoro and Piper voices don't have this limit. Only clone voices you have permission to use.
