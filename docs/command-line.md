# Command Line

This page covers where to find `ccgen`, what it prints, its exit status, and the Agent Skill for AI coding agents. Every command and option is in the [command reference](../skills/ccgen/references/commands.md), and the JSON events `--json` prints are in [json-events.md](../skills/ccgen/references/json-events.md).

[Back to the README](../readme.md)

## Where to Find It

`ccgen` does what the tabs do, from a terminal or a script: it starts from the options saved in **Preferences**, builds each file's job the way the tab does, and writes the same files. It sits beside `CC-Gen-Ultimate.exe` in the installed folder and in the portable folder; the installers can add it to PATH (**Add the ccgen command to PATH**, off by default). From source, run `python -m ccgen`.

A one-file `CC-Gen-Ultimate.exe` built from source with `scripts\build_portable.ps1` has no `ccgen`: a second one-file exe would carry the whole speech and translation stack again.

## Examples

```powershell
ccgen generate "D:\Videos\talk.mp4"                          # talk.srt
ccgen generate "D:\Lectures" --model small --formats srt,vtt  # a folder and its subfolders
ccgen translate "D:\Videos\talk.mp4" --to ur                  # transcribes, then talk_ur.srt
ccgen translate "D:\Subs\talk.srt" --subtitle-language en --to es
ccgen transliterate "D:\Subs\talk_ur.srt" --to roman           # talk_tr_ur_roman.srt
ccgen dub "D:\Videos\talk.mp4" --to es --voices kokoro          # talk_dub_es.mkv
ccgen workflow "D:\Videos" --preset "Urdu subtitles"           # a workflow saved in the Workflow tab
ccgen models list                                             # what's downloaded, and the ids for models download
ccgen settings set translation.target_lang ur                 # the same defaults the app uses
ccgen --help                                                  # every command; ccgen generate --help for its options
```

## Results, Output, and Exit Status

- Results already there are skipped; `--existing replace` writes over them and `--existing keep-both` saves the new ones as `talk (2).srt`.
- `--json` prints one JSON event per line on stdout (progress, each file written, problems, and a closing `done`), for scripts. Words for people go to stderr.
- Exit status: `0` every file done, `1` some failed, `2` the input, an option, a licence, or a folder can't be used, `130` stopped with Ctrl+C (run the same command again to finish).
- NLLB-200, OmniVoice, and XTTS-v2 allow non-commercial use only. A command that would use one stops and says so; `--accept-terms nllb` (or `omnivoice`, `xtts`) accepts its licence on this PC, as the app's licence notice does.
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
