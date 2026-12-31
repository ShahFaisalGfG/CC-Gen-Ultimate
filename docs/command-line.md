# Command Line

This page covers where to find `ccgen`, what it prints, its exit status, and the Agent Skill for AI coding agents. Every command and option is in the [command reference](../skills/ccgen/references/commands.md), and the JSON events `--json` prints are in [json-events.md](../skills/ccgen/references/json-events.md).

[Back to the README](../readme.md)

## Where to Find It

`ccgen` does what the app does, from a terminal or a script: it starts from the options saved in **Settings** and writes the same files. Its `projects` and `voices` commands work on the projects and voices the app shows. It sits beside `CC-Gen-Ultimate.exe` in the installed folder and in the portable folder; the installers can add it to PATH (**Add the ccgen command to PATH**, off by default). On Linux the `.deb` adds the command, and [the AppImage carries it](linux.md#the-command-line). From source, run `python -m ccgen`.

A one-file `CC-Gen-Ultimate.exe` built from source with `scripts\build_portable.ps1` has no `ccgen`: a second one-file exe would carry the whole speech and translation stack again.

## Examples

```powershell
ccgen generate "D:\Videos\talk.mp4"                          # talk.srt
ccgen generate "D:\Lectures" --model small --formats srt,vtt  # a folder and its subfolders
ccgen translate "D:\Videos\talk.mp4" --to ur                  # transcribes, then talk_ur.srt
ccgen translate "D:\Subs\talk.srt" --subtitle-language en --to es
ccgen transliterate "D:\Subs\talk_ur.srt" --to roman           # talk_tr_ur_roman.srt
ccgen dub "D:\Videos\talk.mp4" --to es --voice stock            # talk_dub_es.mp4, with the original music
ccgen dub "D:\Videos\talk.mp4" --to es --background remove      # only the new voices
ccgen workflow "D:\Videos" --preset "Urdu subtitles"           # a workflow saved on the Workflow page
ccgen models list                                             # what's downloaded, and the ids for models download
ccgen settings set translation.target_lang ur                 # the same defaults the app uses
ccgen --help                                                  # every command; ccgen generate --help for its options
```

## Projects and Voices

A project keeps its text, its speakers, and every spoken line, so running it again continues a stopped run or redoes only what was changed. Lines and speakers are counted from 1.

```powershell
ccgen projects new "D:\Videos\talk.mp4" --goal dub --to es --review   # stops before speaking, and prints the project's ID
ccgen projects show ID                                               # its options, speakers, and lines
ccgen projects edit ID --line 4 --text "Hasta mañana"                # correct one line
ccgen projects edit ID --speaker 2 --name Marta --voice stock        # name a speaker and give them a voice
ccgen projects edit ID --current-settings                            # take the models and speed Settings has now
ccgen projects run ID                                                # speak it, or redo only what changed
ccgen projects export ID --formats srt,vtt                           # its lines as subtitle files
ccgen voices list --language ur                                      # saved and stock voices, with what each may be used for
ccgen voices save "D:\Audio\me.wav" --name "My voice" --permission    # then --voice "My voice" in any dub
ccgen voices consent "My voice"                                     # the sentence to read aloud before export or speak
ccgen voices consent "My voice" --recording "D:\Audio\consent.wav"
ccgen voices export "My voice" --out "D:\Backup\me.ccvoice"          # a backup, or for another PC
ccgen voices import "D:\Backup\me.ccvoice"
```

`--permission` says that the person agreed to their voice being used. To export a saved voice or use it with `ccgen speak`, that person also reads a sentence of consent aloud, once. It ends with a one-time code, and it is compared with the saved voice.

## Speech from Text

```powershell
ccgen speak "Good morning." --voice "My voice" --out hello.mp3                  # a saved voice, in its own language
ccgen speak --text-file chapter.txt --voice stock --to es --out chapter.wav     # the best Spanish stock voice
ccgen speak --lines lines.txt --voice "My voice" --to ur --output-dir lines     # 001.wav, 002.wav, ... one for each line
```

`--lines` loads the voice once for all lines. It also takes a JSON list that names the files: `[{"text": "Welcome.", "out": "intro.wav"}]`. With `--lines -` another program writes a line to standard input whenever it needs one, and the voice stays loaded in between.

## Results, Output, and Exit Status

- Results already there are skipped; `--existing replace` writes over them and `--existing keep-both` saves the new ones as `talk (2).srt`.
- `--json` prints one JSON event per line on stdout (progress, each file written, problems, and a closing `done`), for scripts. Words for people go to stderr.
- Exit status: `0` every file done, `1` some failed, `2` the input, an option, a licence, or a folder can't be used, `130` stopped with Ctrl+C (run the same command again to finish).
- Cloned speech gets an inaudible watermark. `ccgen settings set dubbing.watermark false` turns it off.
- `ccgen speak` and `ccgen voices export` say when speech is for non-commercial use only.
- NLLB-200, OmniVoice, and XTTS-v2 allow non-commercial use only. A command that would use one stops and says so; `--accept-terms nllb` (or `omnivoice`, `xtts`) accepts its licence on this PC, as the app's licence notice does. `--voices zonos` clones voices with ZONOS3-Mini, which allows any use.
- `ccgen options` lists every language, model, script, and voice code; `ccgen hardware` shows the GPU and the recommended performance profile.

## For AI Coding Agents

`ccgen` comes with an [Agent Skill](../skills/ccgen/SKILL.md) that teaches coding agents (Claude Code, Codex, Cursor, GitHub Copilot, Gemini CLI, and others) to use it, ask before accepting a model licence, and read its JSON output:

```powershell
ccgen skill install                  # into ~/.agents/skills and ~/.claude/skills
ccgen skill install --agent cursor   # or an agent's own folder
ccgen skill show                     # print it, for agents that can't load skills
npx skills add ShahFaisalGfG/CC-Gen-Ultimate
```

The full command reference and the JSON events are in [skills/ccgen/references](../skills/ccgen/references): [commands.md](../skills/ccgen/references/commands.md) and [json-events.md](../skills/ccgen/references/json-events.md).
