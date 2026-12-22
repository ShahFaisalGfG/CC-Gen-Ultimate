# Troubleshooting

This page lists the problems and messages you may see in CC-Gen-Ultimate and how to fix each one. The log files are under **Preferences > Logs**.

[Back to the README](../readme.md)

| Issue | Solution |
|---|---|
| First run is slow | The selected Whisper/translation/transliteration model is downloading - this only happens once per model |
| Translation/transliteration fails with a language-pair error | Not every language pair has a pre-trained offline model; try translating to/from English as an intermediate step, or pick Hy-MT2, NLLB-200, or MADLAD-400, which translate every pair directly |
| "may not say the same as the original" | The meaning check found lines whose translation drifted; review those subtitles, or try another model under **Preferences > Translation** |
| GUI window doesn't appear | Check the log output for "Embedded API server failed to start" - another process may be holding the local port |
| Slow transcription on CPU | Use a smaller model (`base`/`small`), or `large-v3-turbo` on an NVIDIA GPU, or the Light profile under **Preferences > Performance**. On a PC with four or fewer processor threads, turning off **Keep the PC responsive** there gives the model the thread it leaves free, at the cost of a slower PC while it runs |
| Dubbing takes a long time | Voice cloning is heavy on a CPU; OmniVoice's fast mode (Light and Balanced profiles) takes a quarter of the full-quality time, and Kokoro or Piper voices speak faster than the video plays |
| GPU isn't used | Install the CUDA 12 and cuDNN 9 runtime libraries; with **Run on: Automatic** the app falls back to the CPU when they're missing (the status line shows "Model ready (CPU)"). An older NVIDIA GPU may also be slower than the CPU, which Automatic measures and avoids |
| "needs the Legacy NVIDIA edition" | Your NVIDIA GPU is older than this edition supports (for example a GeForce 940MX or GTX 900 series card); install the Legacy NVIDIA edition to use it |
| Cancel takes a few seconds | Transcription stops at the end of the current 30-second audio window; the status shows "Cancelling..." until then |
| A file shows "Failed" | Hover it to read the error; failed files run again on the next Start |
| "has no audio track" | The video has no sound stream (for example a screen recording made with audio off); there is nothing to caption or clone |
| Dubbing with voice cloning is slow | XTTS-v2 needs a GPU to be quick; on a CPU expect several times the video's length. Kokoro and Piper voices are much faster |
| Dub tab says to accept the XTTS-v2 licence | Click **Review licence** under **Voices** and accept it, or choose Kokoro or Piper voices |
| "line(s) were too long for their time" | Those lines ran more than a second past their time even at the fastest speech, so they were cut short. Raise **Fastest speech**, or shorten the subtitle text |
| "Choose the language of ... in the queue" | The subtitle's name doesn't say its language. Pick it in the file's **Language** box in the queue (select several files to set them together), or rename the file with a language tag such as `movie_en.srt` |
| "Entry Point Not Found" for `libssl-3-x64.dll` at startup | Another program put its own OpenSSL in `C:\Windows\System32`, and older builds loaded it. Reinstall with the current installer: it uses Windows' own TLS and never loads OpenSSL for its interface |
| "Nothing was written in ..., so the text is unchanged" | The subtitles are in a different script from the one chosen under **Scripts**; pick the script they are written in |
| Dubbing doesn't use the GPU | The self-test (`CC-Gen-Ultimate.exe --self-test report.txt`) lists the devices found. Use the Intel GPU edition for Intel Arc or Core Ultra graphics |

Still stuck? [Open an issue](https://github.com/ShahFaisalGfG/CC-Gen-Ultimate/issues) with your log output and CC-Gen-Ultimate version - I'll get back to you.
