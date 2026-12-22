# Privacy Policy

CC-Gen-Ultimate has no accounts, no cloud, no telemetry, and no ads. Your videos, audio, subtitles, dubs, and settings are processed on your PC and never sent to the developer or to anyone else. This page lists every place the app connects to.

## Connections you ask for

- **Model downloads, the first time a feature needs one.** When you start a run that needs a model this PC doesn't have yet, or click **Download** in **Models**, the app downloads it from where its authors publish it and loads it from this PC after that. The `ccgen` command line downloads from the same places.
  - **Hugging Face (huggingface.co):** the Whisper speech recognition models, the translation models (OPUS-MT, NLLB-200, MADLAD-400, Hy-MT2, and the multilingual MiniLM behind the meaning check), the neural transliteration models, Piper voices, OmniVoice, XTTS-v2, and the speaker model voice cloning uses to tell voices apart.
  - **GitHub (github.com):** Kokoro voices.
  - **Argos Translate:** its list of language packages from GitHub (raw.githubusercontent.com), and the packages from argos-net.com.

  Like any download, each request carries the address of the file and your IP address; Hugging Face's download library also names its own version and Python's. Nothing about your files is sent.
- **Checks while a model loads.** Two libraries look online while loading a model this PC already has. Loading a Whisper model asks Hugging Face for that model's list of files, sending only the model's name. Translating with Argos Translate makes its sentence splitter (Stanza) download Stanza's list of models from GitHub (raw.githubusercontent.com). Neither sends your media or subtitles.
- **Pages you open.** The release notes, the download page, and a model's licence page open in your browser when you click them.

## The connection the app makes on its own

- **Updates (GitHub), once a day.** CC-Gen-Ultimate asks GitHub whether a newer version exists; the request carries only the app's name and version. When a new version is out, an installed copy downloads the update for its own edition from GitHub's releases (a small patch when only the app changed) and installs it when you close the app, after checking the publisher's signature and every file's SHA-256 checksum. On mobile data or another metered connection, the download waits until you're off it, unless **Update on metered connections** in **Preferences > Updates** is on. Turn the check off at any time in **Preferences > Updates**; with it off, the app connects only when you click **Check now** in Preferences or **Check for updates** in the About dialog.

[GitHub's privacy statement](https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement) and [Hugging Face's privacy policy](https://huggingface.co/privacy) cover the requests to those sites.

## Inside the app

The window talks to the app's processing engine through a small server inside the app that listens only on the loopback address (127.0.0.1), which other computers can't reach. A second launch, such as Explorer's **Generate Subtitles with CC-Gen-Ultimate**, hands its files to the open window through a pipe that only your Windows account can use. Nothing goes over the network.

## What stays on your PC

- Your videos, audio, subtitles, translations, transliterations, dubs, and saved workflows. Transcription, translation, transliteration, and dubbing run on your own CPU or GPU, and a cloned voice is taken from the video on this PC and used only there.
- The models and voices you downloaded, and your settings, including which model licences you accepted.
- Logs, which record warnings and errors by default and can be turned off in **Preferences > Advanced**, stay on your PC.

## Contact

Questions about privacy: open an issue at https://github.com/ShahFaisalGfG/CC-Gen-Ultimate/issues or email shahfaisalgfg@gmail.com.
