# How It Works

This page covers what CC-Gen-Ultimate does with a file: the steps of each goal, what a project saves, the performance profiles that pick a model for every feature, and every Whisper model, language, translation model, transliteration engine, and voice the app uses.

[Back to the README](../readme.md)

## Pipeline

A project runs the steps its goal needs, one after another, and saves each one as it finishes:

```
Captions       video/audio ─► decode (PyAV) ─► transcribe (faster-whisper) ─► readable lines ─► video.srt
Translate      transcript or subtitles ─► translate whole sentences (best model for the pair + meaning check) ─► video_<lang>.srt
Transliterate  transcript or subtitles ─► convert script (rule or neural engine) ─► video_tr_<source>_<target>.srt
Dub            transcript ─► translate ─► find speakers ─► speak each sentence, hear it back ─► separate the music ─► mix ─► video_dub_<lang>.mp4
Change voice   transcript ─► find speakers ─► speak each sentence in the chosen voice ─► separate the music ─► mix ─► video_dub_<lang>.mp4
```

The models run in a process of their own. If one crashes, the window stays open, the project says so, and **Try again** continues from what was finished.

## Projects

Every file on Home becomes a project, stored in `%LOCALAPPDATA%\CC-Gen-Ultimate\projects`. It keeps the transcript, the translation, every spoken line, and the separated background, each with a fingerprint of what it was made from. Running a project again makes only the pieces whose fingerprint changed:

| What you do | What runs again |
|---|---|
| Stop, close the app, or lose power, then **Continue** | The step or line that was cut short, and what comes after it |
| Correct a result line | That line's speech, and the finished file |
| Correct what was heard in a line | That line's translation and speech, and the finished file |
| Give a speaker another voice | That speaker's lines, and the finished file |
| Change **Music and effects** or **Audio** | The finished file (and the separation, if this project had not needed it before) |
| Choose another language | The translation (lines you had corrected too), the speech, and the finished file |
| Choose **Use current settings** | What the changed models, quality, or speed were used for, except the transcript |

Speakers keep their names and voices when they are told apart again, and a line you gave to a speaker stays with them. A project that `ccgen` runs shows as running elsewhere in the app, and can be changed there once it ends.

Removing a project deletes its folder. The original and the finished files stay.

## Reading Sound

Sound is read on the video's own clock. Where the audio starts later than the picture, has a gap, or is damaged, silence takes its place, so subtitles and speech after it stay in time. When part of the sound can't be read, the project says so.

Silence and music are skipped, which keeps the speech model from making words up in them. Under loud music or effects the voice detector is unsure, and lines would be lost, so there the model listens to everything within three seconds of a sign of a voice. In a 12-minute film with its own subtitles that brought the lost words down from 94 to 25 of 335, and the film took about two and a half times as long to hear. A talk, a lecture, or a podcast is heard as quickly as before.

## Performance Profiles

Every model picker offers **Automatic**, which follows the performance profile under **Settings > Performance**. The first time the app starts on a PC it measures the GPU, memory, and processor, chooses a profile, and says so; it measures again on every start and follows hardware changes unless you picked a profile yourself.

| Profile | Recommended for | Subtitles | Translation | Transliteration | Dubbing |
|---|---|---|---|---|---|
| **Maximum quality** | NVIDIA GPU with 8 GB or more | Whisper large-v3 | Best free model for each pair | Rule-based, and neural from Hindi or Punjabi to Urdu | OmniVoice, full quality |
| **Balanced** | GPU with 4-8 GB, or 8+ CPU cores and 16 GB RAM | Whisper large-v3-turbo | Best free model for each pair | Rule-based, and neural from Hindi or Punjabi to Urdu | OmniVoice, fast mode |
| **Light** | Any other PC | Whisper small | Best free model for each pair | Rule-based | OmniVoice, fast mode |

Choosing a specific model under **Settings > Advanced** overrides the profile for that feature only, and the Performance page marks it as chosen by hand. The **Custom** profile keeps every model and the **Voice cloning quality** (full quality or fast mode) as you set them. Its Automatic choices follow the profile recommended for this PC, and it is kept when the hardware changes. **Use Automatic for every model** hands every choice back to the profile. The choices come from the quality benchmark in [`scripts/eval`](../scripts/eval/README.md), which scores each model on professional reference translations (FLORES-200) and on native speakers (FLEURS) in every supported language.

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

Choose the model under **Settings > Advanced**. Every model is free and runs offline on CTranslate2 - 8-bit on the CPU, or on an NVIDIA GPU when one works.

| Model | Quality | Speed (CPU) | Download | Licence |
|---|---|---|---|---|
| **Automatic** *(default, recommended)* | The best free model for each language pair: OPUS-MT, with Hy-MT2 into Japanese, Korean, and Chinese and from Japanese and Korean | As below | As below | Free for any use |
| **OPUS-MT** | Accurate; keeps names and technical terms such as GitHub | Fast (about half a second per sentence) | 300-900 MB per direction, stored at a quarter of that | Apache-2.0 / CC-BY-4.0 |
| **NLLB-200 1.3B** | Equally faithful, strongest from Urdu into English; every pair directly | About 2x slower | 1.3 GB once | CC-BY-NC-4.0 (non-commercial use; asks once for your agreement) |
| **Hy-MT2 1.8B** | Most accurate into Japanese, Korean, and Chinese and from Japanese and Korean; keeps names and technical terms; every pair directly | A few seconds per sentence | 1.1 GB once | Apache-2.0 |
| **MADLAD-400 3B** | Good; every pair directly | Slow without an NVIDIA GPU (several seconds per sentence) | 2.8 GB once | Apache-2.0 |
| **Argos Translate (light)** | Rougher; can mistranslate terms | Fast | About 100 MB per direction | MIT / CC-BY |

- **Through English** - OPUS-MT and Argos have one model per direction to or from English; other pairs (for example Urdu to French) are translated through English. OPUS-MT has no Japanese, Korean, or Chinese target and no usable Korean model, and translates Japanese less accurately, so Automatic uses Hy-MT2 there. From Chinese, OPUS-MT kept the meaning better.
- **For dubbing** - when a translation will be spoken, the meaning check also prefers, among nearly equally faithful candidates, the one that takes about as long to say as the original line, so the dub needs less speeding up.
- **Meaning check** - always on. The last step produces several candidate translations, and a small multilingual model (120 MB) keeps the one whose meaning stays closest to the original sentence, preferring candidates that keep names and technical terms. Lines that may still drift are listed in a note on the file so you can review them. It catches invented or dropped content; a single mistranslated word inside an otherwise faithful sentence is up to the model itself.

## Transliteration Engines

The script a text is in is told from its language and its letters, so Urdu written in Roman letters is recognized as Roman. **More options > Written in** names it when that guess is wrong.

Urdu's Arabic-derived script doesn't romanize the way a purely academic transliteration scheme assumes - "کیا حال ہے پیارے؟" should read as **"kya haal hai piyare?"**, not a string of diacritics. Urdu also leaves out its short vowels. The built-in converter learned from how people spell 25,000 words which vowels belong between which letters, and keeps a list of the words that follow no rule, so "مجھے نہیں معلوم" becomes "mujhe nahi maloom". On 1,000 sentences it never saw, 77 of 100 words read as the people who wrote them out spelled them, and from Roman Urdu back to Urdu 85 of 100 are letter for letter the same.

CC-Gen-Ultimate ships two engines so you can pick the right trade-off:

| Engine | Speed | Download | Best For |
|---|:---:|---|---|
| **Automatic** *(default)* | Follows the profile | As below | Rule-based, and neural from Hindi or Punjabi to Urdu except on the Light profile |
| **Rule-based** | Fast | None - built in | Urdu and Roman Urdu, every other script, instant results |
| **Neural** | Slower | ~50 MB - 2 GB on first use, per direction | Hindi or Punjabi to Urdu |

Between Urdu and Roman Urdu the built-in rules are also the more accurate choice. On 100 of those sentences the neural model got 71 of 100 words right into Roman, where the rules get 78, and 78 into Urdu, where they get 85, and it took minutes instead of a fraction of a second. Neural converts those directions only when you choose it.

> **Note:** the neural engine's Hindi→Urdu model is distributed under an unclear license (its upstream repository ships an empty `LICENSE` file). It's included because it's currently the only option for that direction, but if you have licensing concerns, stick to the rule-based engine - it's fully open-source (0BSD) and available offline by default.

## Dubbing Voices

**Dub** and **Change voice** (and Dub workflow steps) can use these voices:

| Voices | Sounds like | Speed | Download | Languages |
|---|---|---|---|---|
| **Automatic** *(default)* | Each original speaker, through OmniVoice | Follows the profile | As below | All |
| **Voice cloning (OmniVoice)** | Each original speaker, with native pronunciation | Best with an NVIDIA GPU; on a CPU, several minutes per minute of speech in fast mode | 3.3 GB once | All, including Urdu |
| **Voice cloning for any use (ZONOS3-Mini)** | Each original speaker, for commercial work too | Runs on the processor, 2 to 3 minutes per minute of speech on a 4-core laptop | 2 GB once | All; six need a voice recorded in the same language (see **Voices from another language**) |
| **Voice cloning (XTTS-v2)** | Each original speaker | Slow without a GPU | 1.9 GB once | All except Urdu |
| **Natural voices (Kokoro)** | Natural stock voices | Fast on any computer | 350 MB once | English, Spanish, French, Hindi, Portuguese |
| **Light voices (Piper)** | Clear but more synthetic stock voices | Fast | About 60 MB per voice | All except Japanese and Chinese, including Urdu |
| **Your saved voices** | The person you recorded | As voice cloning | None | As voice cloning |

Japanese and Chinese are dubbed with voice cloning only: their stock voices need pronunciation dictionaries the app doesn't include, and without them they can't read kanji or hanzi.

- **Speakers** - the app tells the speakers of the original apart, with a small model (WeSpeaker, 26 MB, downloaded once), and gives each one a voice: their own, cloned, or a different stock voice each, matched to how high they speak. In a project each speaker can be renamed and given any other voice. **One voice for everyone** (under **More options**) skips telling them apart.
- **Saved voices** - **Voices > My voices** keeps voices you record, take from a file, or save from a speaker in a project. A sample is 3 seconds or longer (10 to 15 is best), is kept with its words, and needs your confirmation that you may use the voice. From a file where several people speak, the one who speaks most is saved. **Export** writes a voice with its recording, words, and consent to one `.ccvoice` file, and **Import** adds it on another PC.
- **Consent for other programs** - before a saved voice is exported or used by `ccgen speak`, the person whose voice it is reads one sentence aloud, on this PC or in a recording they send. It ends with a one-time code, so an old recording doesn't pass. Speech recognition hears the words, and the model that tells speakers apart compares the voice with the saved one. This check can be mistaken about two people who sound much alike, so it doesn't replace asking. Projects and dubs in the app need only your confirmation.
- **The format** - [The voice format](voice-format.md) describes the files.
- **Recording a voice** - **Record** shows a text one sentence at a time, 3 sentences or 10, in any of the 13 languages (Urdu in its own script or in Roman letters). It first listens to the empty room and says when it is too loud. Each sentence ends by itself when you stop speaking, and is checked at once: too quiet, too loud, noise behind the voice, too long. Whisper checks the words while you read on; a sentence it heard differently comes back at the end, and **Keep it anyway** keeps it when you did read it as written. The sentences heard most clearly make the sample, up to 15 seconds, and the rest is kept with the voice. At the end the clone says a sentence you didn't read, beside the recording: keep the voice, or read the least clear sentences again. The microphone is open only while the page shows, and everything stays on your PC.
- **Speaking a text** - **Voices > Speak** speaks any text with a voice of yours or a stock voice. The language is recognised from the text, and the text is spoken a sentence at a time, with a short pause after each and a longer one after a paragraph. Finished sentences can be heard while the rest is made. Each one is kept, so after a change only the new sentences are spoken, and **Say it again** makes another take of one. Cloned sentences are heard back and spoken again when they come out garbled, as in a dub. Save the speech as MP3 or WAV; the text and its speech stay on the page, also after a restart, until you press **Clear**.
- **Music and effects** - Bandit v2 (81 MB) separates the original voices from everything else in the soundtrack. The new speech is mixed over what remains, at the loudness the original voices had. **Keep** leaves the background as it was, **Quieter** makes it about half as loud, and **Remove** leaves only the new voices.
- **Timing** - speech is spoken a sentence at a time, so a sentence split over several subtitles is said once, with natural intonation, in the time of all of them. Each sentence starts exactly when its first subtitle does. A sentence that doesn't fit before the next one is spoken faster, up to the **Fastest speech** limit (1.35x by default); if it is still too long, it may run up to a second into the next sentence's time, which then starts a little later. Only beyond that, or past the end of the video, is it cut short, with a note on the file. OmniVoice knows how long a line will take before speaking it, so it speaks the line at the right speed in one pass; Kokoro learns that from the first lines it speaks; XTTS-v2 reuses the work already done for a line, so speeding it up costs a fraction of speaking it again; ZONOS3-Mini plays the finished line faster at the same pitch.
- **Devices** - with **Run on: Automatic**, Kokoro and Piper voices time a short sample on each GPU and the CPU and use the fastest (small voices often run faster on the CPU than on integrated graphics). The choice is kept until the app closes, so later jobs start sooner. A strong NVIDIA GPU (GTX 16 series or newer with 8 GB or more) runs OmniVoice straight away; any other GPU is timed against the CPU on a short line, and the faster one is kept. On a GPU with too little memory for the whole model, only the part that does most of the work moves to the GPU. XTTS-v2 uses the first GPU that loads it, and ZONOS3-Mini always runs on the processor, as a program of its own that ends with the app. Speech recognition and translation time an older NVIDIA GPU that can only run them at full precision against the CPU in the same way. A GPU that fails on a line hands the rest of the job to the CPU. On the CPU, Kokoro speaks up to four lines at the same time where the processor has threads to spare.
- **Fast mode** - OmniVoice refines each line in 32 steps on the Maximum quality profile and in 8 on the others, unless the Custom profile sets the voice cloning quality. The benchmark measured the same intelligibility and speaker similarity in Urdu at a quarter of the time.
- **Watermark** - speech in a cloned voice carries an inaudible mark that says a computer made it. Anybody can check a recording for it with Resemble AI's free detector, [Perth](https://github.com/resemble-ai/Perth): `perth FILE --extract`. In tests it was still found after MP3 compression and in a single second of speech; loud music or noise over the voice can hide it. Turn it off under **Settings > Dubbing > Watermark cloned voices**; a project made before that takes the change over with the other settings, without speaking its lines again. Stock voices aren't marked.
- **Line check** - cloned voices are sampled, so now and then a line comes out garbled or keeps talking past its text. Every cloned line is transcribed back with Whisper; one that doesn't match its text is spoken again (up to twice) and the best take is kept. Lines still unclear afterwards are listed in a note on the file.
- **Voices from another language** - OmniVoice copies an English speaker into any of the 13 languages. ZONOS3-Mini does so clearly in English, French, German, Portuguese, Russian, Spanish, and Turkish. In Arabic, Chinese, Hindi, Japanese, Korean, and Urdu it is clear with a voice recorded in that language, but lines were garbled or broke off with English voices. A dub from another language into Hindi or Urdu therefore uses a stock voice marked **Any use** in its place, with a note on the file. The other four have no such stock voice, so ZONOS3-Mini speaks them, with a note to listen to the result.
- **Fallback** - if the chosen voices can't speak a language (XTTS-v2 has no Urdu, for example), the first stock voice that can is used and the file shows a note saying so.
- **Result** - the new audio replaces the original in a copy of the video, in the same format where it can hold it (MP4 stays MP4, otherwise MKV); pictures, subtitles, and chapters are copied unchanged. **Add as a second audio track** keeps the original audio beside the dub, tagged with its language, and **Play the dub by default** (in **Settings > Dubbing**) makes players start with the dub. **Audio only** writes a WAV file, as a subtitle file on its own does.
- **Licence** - OmniVoice's model is released under a Creative Commons Attribution-NonCommercial licence and XTTS-v2 under the [Coqui Public Model License](https://coqui.ai/cpml); both allow non-commercial use of the model and the audio it creates. The app asks you to accept each one once before its first use, and offers ZONOS3-Mini in their place: its Apache-2.0 licence allows any use. Kokoro voices are free for any use too. Each Piper voice has the licence of the recordings it was trained on, so the Voices page labels it **Any use**, **Personal use only**, or **Check its licence**. For commercial work choose ZONOS3-Mini or a voice marked **Any use**. Only clone voices you have permission to use.
