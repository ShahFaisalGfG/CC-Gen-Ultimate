"""Goes through CC-Gen-Ultimate's jobs as a user would, with an installed copy's ccgen command.

    python scripts/test_as_user.py CCGEN [ARGUMENT ...]

CCGEN is the command to test, with what it always takes: `ccgen`, or an AppImage and `cli`. It speaks a
short subtitle file with a stock voice, makes subtitles of that recording, translates and transliterates
them, dubs the recording into another language, speaks a text into an MP3, and corrects a project's line, and checks what each job
wrote. The models come from their own sites (about 1 GB, none with a licence to accept), and settings and
projects are written, so it runs on a clean PC or in a container, not on one in use
(.github/workflows/installers.yml). Needs nothing but Python.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

SUBTITLES = """1
00:00:00,500 --> 00:00:04,000
Good morning, and welcome to the city library.

2
00:00:05,000 --> 00:00:09,000
The history books are on the second floor, next to the window.

3
00:00:10,000 --> 00:00:14,000
We close at eight o'clock in the evening.
"""
_LONGEST = 1800  # seconds one command may take, its download included
_URDU = re.compile(r"[\u0600-\u06ff]")


class Failed(Exception):
    """A job didn't do what a user expects; the message says how."""


def run(command: list[str], *arguments: object) -> str:
    """One command's output; its messages are shown when it fails."""
    line = [*command, *map(str, arguments)]
    done = subprocess.run(line, capture_output=True, encoding="utf-8", errors="replace", timeout=_LONGEST)
    if done.returncode:
        raise Failed(f"{' '.join(line)}: exit {done.returncode}\n{done.stdout[-3000:]}\n{done.stderr[-3000:]}")
    return done.stdout


def written(command: list[str], *arguments: object) -> Path:
    """The one file a job writes, from its JSON events."""
    events = [json.loads(line) for line in run(command, *arguments, "--json").splitlines()]
    files = [event["path"] for event in events if event["event"] == "file"]
    if len(files) != 1 or not events[-1]["ok"]:
        raise Failed(f"{arguments[0]} wrote {files}: {events[-1]}")
    return Path(files[0])


def text_of(subtitle: Path) -> str:
    """The words of an SRT file, without its numbers and times."""
    lines = subtitle.read_text(encoding="utf-8-sig").splitlines()
    return " ".join(line for line in lines if line.strip() and "-->" not in line and not line.strip().isdigit())


def expect(right: bool, what: str) -> None:
    if not right:
        raise Failed(what)


def expect_words(subtitle: Path, words: tuple[str, ...], least: int) -> str:
    """The file's text, with at least so many of the words that must be in it."""
    text = text_of(subtitle)
    found = [word for word in words if word in text.lower()]
    expect(len(found) >= least, f"{subtitle.name} says {text!r}, with only {found} of {words}")
    return text


def seconds_of(recording: Path) -> float:
    with wave.open(str(recording)) as sound:
        return sound.getnframes() / sound.getframerate()


def jobs(command: list[str], folder: Path):
    """Each job's name and what it made, one after another."""
    yield "version", run(command, "--version").strip()
    yield "hardware", json.loads(run(command, "hardware", "--json"))["summary"]
    run(command, "skill", "install", "--dir", folder / "skills", "--json")
    expect((folder / "skills" / "ccgen" / "SKILL.md").is_file(), "the skill wasn't installed")
    yield "skill", "installed"

    talk = folder / "library talk.srt"  # a space, as in many names
    talk.write_text(SUBTITLES, encoding="utf-8")
    spoken = written(command, "dub", talk, "--subtitle-language", "en", "--to", "es", "--voice", "stock")
    # The last line starts at 10 s and takes about 2; the voice varies a little from run to run.
    expect(11 < seconds_of(spoken) < 18, f"{spoken.name} is {seconds_of(spoken):.1f} s long")
    yield "speak a subtitle file in Spanish", f"{spoken.name}, {seconds_of(spoken):.1f} s"

    heard = written(command, "generate", spoken, "--spoken-language", "es", "--model", "base")
    yield "subtitles from speech", expect_words(
        heard, ("biblioteca", "historia", "libros", "ventana", "piso", "planta", "ocho", "noche", "tarde"), 5)

    urdu = written(command, "translate", talk, "--subtitle-language", "en", "--to", "ur")
    text = text_of(urdu)
    expect(len(_URDU.findall(text)) > 40, f"{urdu.name} says {text!r}")
    yield "translate into Urdu", text
    roman = written(command, "transliterate", urdu, "--to", "roman", "--engine", "rule")
    text = text_of(roman)
    expect(not _URDU.search(text) and len(text.split()) > 15, f"{roman.name} says {text!r}")
    yield "Roman Urdu", text

    again = written(command, "dub", spoken, "--spoken-language", "es", "--to", "en", "--model", "base",
                    "--voice", "stock", "--audio", "only")
    back = written(command, "generate", again, "--spoken-language", "en", "--model", "base")
    yield "dub a recording into English", expect_words(
        back, ("library", "history", "books", "window", "floor", "eight", "evening", "close"), 5)

    lines = folder / "lines.json"
    lines.write_text(json.dumps([{"text": "The library closes at eight in the evening.", "out": "closing.mp3"}]), "utf-8")
    speech = written(command, "speak", "--lines", lines, "--to", "en", "--output-dir", folder / "speech")
    heard = written(command, "generate", speech, "--spoken-language", "en", "--model", "base")
    yield "speak a text into an MP3", expect_words(heard, ("library", "closes", "eight", "evening"), 3)

    made = [json.loads(line) for line in
            run(command, "projects", "new", talk, "--goal", "translate", "--to", "es", "--json").splitlines()]
    project = next(event["id"] for event in made if event["event"] == "project")
    run(command, "projects", "edit", project, "--line", 1, "--text", "Bienvenidos a todos.")
    run(command, "projects", "run", project, "--json")
    exported = json.loads(run(command, "projects", "export", project, "--formats", "srt", "--json"))["files"]
    expect(len(exported) == 1, f"the project was exported as {exported}")
    yield "correct a project", expect_words(Path(exported[0]), ("bienvenidos a todos", "libros"), 2)
    run(command, "projects", "delete", project)
    yield "delete a project", "done"


def main(command: list[str]) -> int:
    """Run every job, or stop at the first that fails."""
    if not command:
        print(__doc__)
        return 2
    os.environ["PYTHONIOENCODING"] = "utf-8"
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        started = time.monotonic()
        try:
            for name, result in jobs(command, Path(folder)):
                print(f"PASS {name} ({time.monotonic() - started:.0f} s): {result}", flush=True)
                started = time.monotonic()
        except (Failed, subprocess.TimeoutExpired, OSError, StopIteration, ValueError) as error:
            print(f"FAIL {type(error).__name__}: {error}", flush=True)
            return 1
    print("Every job did what a user expects.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
