# Troubleshooting

This page lists the problems and messages you may see in CC-Gen-Ultimate and how to fix each one. The log files are under **Settings > Logs**.

[Back to the README](../readme.md)

| Issue | Solution |
|---|---|
| First run is slow | The selected Whisper/translation/transliteration model is downloading - this only happens once per model |
| Translation/transliteration fails with a language-pair error | Not every language pair has a pre-trained offline model; try translating to/from English as an intermediate step, or pick Hy-MT2, NLLB-200, or MADLAD-400, which translate every pair directly |
| "may not say the same as the original" | The meaning check found lines whose translation drifted; review those subtitles, or try another model under **Settings > Advanced** |
| "The engines didn't start" or "The engines aren't answering" | The models run in a second process on this PC. Security software may have stopped it: allow `CC-Gen-Ultimate.exe`, then start the app again. The log says why it ended |
| "The engine stopped unexpectedly while it worked on this file" | A model crashed, often because memory ran out. The app starts the engine again by itself; choose **Try again** and the project continues from what was finished. Closing other programs uses less memory, and so does the Light profile: choose it under **Settings > Performance**, then **Use current settings** in the project |
| Slow transcription on CPU | Use a smaller model (`base`/`small`), or `large-v3-turbo` on an NVIDIA GPU, or the Light profile under **Settings > Performance**. On a PC with four or fewer processor threads, turning off **Keep the PC responsive** there gives the model the thread it leaves free, at the cost of a slower PC while it runs |
| Dubbing takes a long time | Voice cloning is heavy on a CPU; OmniVoice's fast mode (Light and Balanced profiles) takes a quarter of the full-quality time, and Kokoro or Piper voices speak faster than the video plays |
| GPU isn't used | Install the CUDA 12 and cuDNN 9 runtime libraries; with **Run on: Automatic** the app falls back to the CPU when they're missing (the status line shows "Model ready (CPU)"). An older NVIDIA GPU may also be slower than the CPU, which Automatic measures and avoids |
| "needs the Legacy NVIDIA edition" | Your NVIDIA GPU is older than this edition supports (for example a GeForce 940MX or GTX 900 series card); install the Legacy NVIDIA edition to use it |
| Stopping takes a few seconds | Transcription stops at the end of the current 30-second audio window; the status shows "Stopping..." until then |
| A project failed | Open it to read why, then choose **Try again**; it continues from what was finished |
| A changed setting makes no difference to a project | A project keeps the options it was made with. Choose **Use current settings** under its **Project options** |
| "has no audio track" | The video has no sound stream (for example a screen recording made with audio off); there is nothing to caption or clone |
| The microphone can't be recorded | In Windows, open **Settings > Privacy & security > Microphone** and turn on **Let desktop apps access your microphone**; then choose the microphone again on the recording page |
| A sentence is refused although it was read right | Speech recognition can mishear a name or an accent. Read it once more, or press **Keep it anyway** |
| Dubbing with voice cloning is slow | XTTS-v2 needs a GPU to be quick; on a CPU expect several times the video's length. Kokoro and Piper voices are much faster |
| The app asks to accept a voice's licence | Click **Review licence** and accept it, or choose a stock voice |
| "line(s) were too long for their time" | Those lines ran more than a second past their time even at the fastest speech, so they were cut short. Shorten those lines in the project and press **Update**, or raise **Fastest speech** under **Settings > Dubbing** and choose **Use current settings** in the project |
| "Choose the language ... is in" | Neither the subtitle's name nor its text tells its language for sure. Pick it under **Subtitle language**, or rename the file with a language tag such as `movie_en.srt` |
| "Entry Point Not Found" for `libssl-3-x64.dll` at startup | Another program put its own OpenSSL in `C:\Windows\System32`, and older builds loaded it. Reinstall with the current installer: it uses Windows' own TLS and never loads OpenSSL for its interface |
| "Nothing was written in ..., so the text is unchanged" | The text is in a different script from the one chosen; pick the script it is in under **More options > Written in** |
| "The text is already written in ..." | The text is in the script you asked for already; choose another one. If that's wrong, pick the script it is in under **More options > Written in** |
| "Running in another window or command" | `ccgen` or another copy of the app works on this project. It can be changed here once that ends |
| Music is still heard with **Remove**, or voices with **Keep** | Separation isn't perfect when people sing or talk over loud music. **Quieter** hides most of what is left |
| Dubbing doesn't use the GPU | The self-test (`CC-Gen-Ultimate.exe --self-test report.txt`) lists the devices found. Use the Intel GPU edition for Intel Arc or Core Ultra graphics |

Still stuck? [Open an issue](https://github.com/ShahFaisalGfG/CC-Gen-Ultimate/issues) with your log output and CC-Gen-Ultimate version - I'll get back to you.
