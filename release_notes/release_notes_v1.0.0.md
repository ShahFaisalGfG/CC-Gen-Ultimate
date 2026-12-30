# CC-Gen-Ultimate 1.0.0

The first Windows release of CC-Gen-Ultimate: a free, fully offline subtitle and dubbing studio. Drop in video, audio, or subtitle files and get subtitles, translations, transliterations, and dubbed audio without uploading anything.

## Highlights

- **Dubbing with voice cloning.** The new Dub tab speaks subtitles and adds the speech to the video as a new audio track, keeping the original. OmniVoice clones each original speaker's voice with native pronunciation in all 13 languages, Urdu included (it tells the speakers apart on its own); XTTS-v2 is also available, and Kokoro and Piper offer fast stock voices. Every cloned line is heard back with Whisper and spoken again if it came out garbled. Speech is spoken a sentence at a time, so a sentence split over several subtitles keeps its natural intonation; each sentence starts on its first subtitle's time and is sped up a little, or runs up to a second long, rather than losing its last words.
- **Performance profiles.** On first start the app measures the GPU, memory, and processor and picks Maximum quality, Balanced, or Light; every model picker's Automatic choice follows the profile, so a strong PC gets the largest models and an ordinary laptop the lighter ones. Change it under Preferences > Performance, choose Custom to pick every model and the voice cloning quality yourself, or choose a model on any tab to override the profile for that feature.
- **Keep the PC responsive.** On by default under Preferences > Performance: models running on the processor leave one of its threads free for Windows, so the PC stays quick to use during long jobs. Nothing else is held back, and work on a GPU is unaffected. The `ccgen` command line follows the same setting (`ccgen settings set performance.keep_responsive false` turns it off).
- **A tab for every job.** Generate, Translate, Transliterate, and Dub each have their own queue, settings, and Start button, so no step quietly depends on another. Finished results can be sent to another tab with their language.
- **Workflows.** The Workflow tab chains steps you choose, for example Generate, Translate to Spanish, then Dub, and runs every queued file through all of them. Steps can be added, removed, and reordered, and each one says which text it uses.
- **Readable subtitles out of the box.** Speech is split into proper subtitle cues using word timings: two balanced lines of up to 42 characters, breaks at sentence ends, commas, and pauses, a comfortable minimum display time, and no overlapping cues. Long sentences are split evenly instead of leaving a one-word cue behind.
- **More accurate transcription.** Long recordings no longer drift into repeated or invented text, silent stretches are skipped safely, and language detection listens to more than the first 30 seconds so music intros don't fool it.
- **New `large-v3-turbo` model.** Close to `large-v3` accuracy at a fraction of the time.
- **Better translations.** The Automatic translation model picks the best free model for each language pair, measured against professional reference translations: OPUS-MT for most pairs, which keeps technical terms and names (GitHub, ML Ops) and runs fast on any computer, and Hy-MT2 into Japanese, Korean, and Chinese, which are now translation targets too, and from Japanese and Korean. NLLB-200, MADLAD-400, and Argos Translate can be chosen in Preferences. A meaning check, always on, picks among several candidate translations the one closest to the original sentence and lists lines that may still drift; for a dub it also prefers the candidate that takes about as long to say. Whole sentences are translated and then mapped back onto the subtitle timing, and pairs without a direct model (for example Urdu to French) work through English.
- **GPU support.** With an NVIDIA GPU and CUDA installed, transcription runs on the GPU automatically. Dubbing uses NVIDIA, AMD, Intel, or Apple GPUs: Kokoro and Piper voices pick whichever device runs them fastest, OmniVoice voice cloning uses a strong GPU straight away and times a smaller one against the CPU, an Intel GPU edition runs transcription and voice cloning on Intel Arc and Core Ultra graphics, and a Legacy NVIDIA edition does the same on older NVIDIA GPUs such as the GeForce 940MX and GTX 900 series. If a GPU can't be used, the app falls back to the CPU on its own.
- **Real batch processing.** Every file in the queue is processed, one after another in the order it was added, with per-file progress, status, and error messages. Cancel stops the current file and keeps the rest queued; Start picks up where you left off. The queue keeps what is happening on top: the file being processed, then failed files, then the files still to come, then the finished ones, each group in the order the files were added. A file glides to its new place as its status changes, and the list keeps its scroll position.
- **No separate ffmpeg install.** Audio is decoded inside the app, so video and audio files work right after installing, with no temporary audio files written to disk. Videos without a sound track now fail with a clear message.
- **Automatic updates.** Once a day the app checks GitHub for a new version, downloads the update for its own edition in the background, and installs it when you close the app; **Restart now** installs it at once without cutting a job short. When only the app changed, the update is a patch of tens of megabytes instead of the whole installer. Every update must carry the publisher's signature and match its SHA-256 checksums before it runs. On mobile data or another metered connection the download waits until you're off it, unless **Update on metered connections** (off by default) is on; **Update** in the notice still downloads it there. Checking and installing can each be turned off in Preferences > Updates.
- **A privacy policy.** The [privacy policy](https://github.com/ShahFaisalGfG/CC-Gen-Ultimate/blob/main/PRIVACY.md), which the installers show before they install, lists every connection the app makes: model downloads, the daily update check, and the checks two model libraries make while loading a model.
- **Large folders load instantly.** Adding a folder scans it and all subfolders in the background. Thousands of files appear within a second while the window stays responsive.

## Redesigned interface

- New layout: one tab per job, each with its queue on the left, Settings and live Results on the right, and an action bar with overall progress, the current step, and Start / Cancel. Overall progress counts every step of a file, so it never jumps backwards.
- Live results show each subtitle with its translation underneath as it is produced, and stay visible after the run.
- Choose where subtitles are saved, or keep them next to each source file. "Open output folder" appears when a run finishes.
- A new app icon: a bold white "CC" on a pink-to-violet tile that stays readable at taskbar size, in the same shape as gfgLock's icon. The splash screen's progress bar uses its colours, and `scripts/make_icons.py` draws every size and the `.ico`.
- Every window resizes from any edge, follows the Windows light or dark theme (including switching while the app is open), and uses consistent icons and colors with readable contrast. Buttons, switches, and lists ease between their hover, pressed, and on states, and nothing moves while Windows' **Animation effects** setting is off.
- A chosen tab or Preferences section shows its icon filled, and the others outlined, with a small spring as it fills. These icons come from Microsoft's Fluent System Icons.
- Scroll bars are slim and rounded in the app's own colors. They widen under the pointer, fade out a moment after scrolling, and sit in a lane beside lists and pages, so they never cover a row, a card, or a button.
- Tooltips match the window's theme, appear just below what they describe (above it at the window's bottom edge), and wrap long text. They name the icon buttons and explain the choices that need it; a queued file shows its whole path when the row cuts it short. Download badges show which models are already on this computer.
- File names, titles, and messages always show as plain text, never as formatting.
- Preferences save each change as you make it, and About lists every shortcut with links to the privacy policy, the licences, and reporting a problem.
- The PC stays awake while files are processed or a model downloads.
- Keyboard shortcuts: **Ctrl+O** add files, **Ctrl+Shift+O** add folder, **Ctrl+Enter** start, **Esc** cancel, **Ctrl+,** preferences, **Ctrl+M** manage models, **Ctrl+1 to Ctrl+5** switch tabs, **Delete** remove selected files, **F1** about.
- Preferences are organized into General, Performance, Transcription, Translation, Transliteration, Dubbing, Subtitles, Updates, and Logs. Options changed on a tab stay as set when preferences are saved.

## Fixes

- Fixed only the first file in the queue being processed when several were added.
- Fixed Cancel having no effect once transcription had started.
- Fixed long speech being cut off in subtitle files (text past two lines was dropped).
- Fixed preferences occasionally being lost when saving, and settings.json being left damaged after a crash during a save.
- Fixed the logging preferences having no effect; logs are now written to `%APPDATA%\CC-Gen-Ultimate\logs` and can be opened or cleared from Preferences.
- Fixed models being reloaded for every file and kept in memory after processing finished.
- Fixed the window freezing while checking which models are downloaded.
- Fixed Start being available with no output format selected.
- Japanese and Chinese stock voices, which produced garbled speech (Kokoro) or failed to load (Piper), are no longer offered; those languages are dubbed with voice cloning.
- Fixed the last dubbed line being cut off without a warning when it ran past the end of the video.
- Fixed OmniVoice failing on GPUs with 4 GB or less, and running in reduced precision on the CPU after a GPU failure; on a small GPU the audio codec now stays on the CPU.
- Fixed transcription and translation never using NVIDIA GPUs that support only full precision; they are now timed against the CPU and used when faster.
- Preferences > Performance now names the edition that can use an NVIDIA GPU this edition can't.
- Fixed OmniVoice dubs making a short "hiccup" sound and pausing before many lines: the voice sample now holds only whole words, and its transcript matches it word for word.
- Fixed files opened with CC-Gen-Ultimate while its window was already open now and then being lost on a busy PC.
- Fixed SRT cue numbers skipping values and WebVTT files breaking on `<` or `&` in the text.
- The Hindi/Punjabi to Urdu neural engine no longer cuts off long lines and runs noticeably faster.
- Fixed `ccgen transliterate file_ur.srt --to roman` refusing the file as already written in Roman until another script was saved in Preferences.
- Fixed a command that was killed or cut off by a power failure leaving its hidden work folder beside the video until the app window was next opened. The next command clears it too.
- Settings, Models, and the hardware check answer about 3 seconds after the app opens. They waited 15 seconds or more for the speech libraries, which now load behind them.
- Typing in a list finds the entry that begins with the letters typed together: "spa" goes to Spanish. Each letter searched on its own before, so it ended on Arabic.
- A drive that was pulled out during a job is named, with what to do. The message had no name in it.
- A screen reader says what the number boxes in Settings are, and which project a button acts on.
- Fixed the reason a file failed being lost when its name begins with a small letter, a number, or a letter of another script, such as "talk.mp4 has no audio track".
- `ccgen models list`, and files `ccgen` skips because their results are there, answer in a sixth of the time: the speech and translation libraries load only when a file is worked on.
- The app's processing engine answers only its own window: each start makes a new key, so other programs, other Windows accounts on the PC, and web pages can't give it work.
- Roman Urdu reads as people type it: "مجھے نہیں معلوم" gives "mujhe nahi maloom", where it gave "mjhe nahi malom". Spellings and rules learned from native speakers fill in the short vowels Urdu leaves out, built in and offline. Roman Urdu to Urdu improves the same way.
- A film's first captions come in seconds, and Stop acts in seconds: long files are heard in parts of five minutes, cut in a pause. The time left follows the length of the file from the start.
- Home remembers what you asked for last. The goal, the language or script, the voice, and the choice for music are there again at the next start, so the usual job is: drop a file, press Start.
- The language of a subtitle file is told from its text when its name doesn't say it.
- Subtitle files saved in older encodings (Windows Arabic, Cyrillic, Turkish, and Western, Shift-JIS, EUC-JP, EUC-KR, GB18030, Big5, UTF-16) are read. They failed with "Something went wrong".
- Saving a voice from a long recording listens only until there is enough speech.
- Fixed the Workflow page not scrolling.
- Enter saves in the dialogs that ask for a name.
- A saved workflow file that can't be read is kept beside the new one, never written over.

## Known limitations

- Cancelling during transcription takes effect at the end of the current 30-second audio window, which can take several seconds on a CPU with larger models, and up to about 20 seconds while a part of the file is prepared.
- GPU acceleration needs an NVIDIA GPU with the CUDA 12 and cuDNN 9 runtime libraries installed; otherwise the CPU is used.
- Translating a subtitle file (SRT, VTT, and so on) needs its language. It is told from a name like `movie_en.srt` or from the text; when neither is clear, the app asks.
- Voice cloning is slow without a GPU (OmniVoice's fast mode takes several minutes per minute of speech on a 4-core CPU), and the OmniVoice and XTTS-v2 models allow non-commercial use only. Background music in the original audio can make cloned voices less clear.

## Install

Download one of the installers below. The per-user installer needs no administrator rights. Models download once, the first time each one is used, and work offline afterwards.

An installer over GitHub's 2 GiB file limit comes with parts (`..._installer-1.bin`, `-2.bin`, ...): download them into the same folder as its `.exe` and run the `.exe`. The `.7z` (or `.7z.001` and the volumes after it) is the app unpacked into a folder, for running without installing; it can't update itself. The `..._patch_installer.exe` files are for the in-app updater.
