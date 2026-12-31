# cli_speak.py - `ccgen speak`: a text, or many lines of a file, as speech (see ccgen/cli.py)
#
# It does what the app's Voices > Speak page does. Every line of a file becomes a job and a sound file of
# its own; the voice's model is loaded for the first one and stays loaded for the rest. With `--lines -`
# another program, such as Demo Video Studio, keeps ccgen open and writes a line whenever it needs one.

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Callable, Iterator, NamedTuple, Optional

from ccgen.api.schemas.job import parse_task_config
from ccgen.cli import EXISTING, Console, UsageError, chosen_options
from ccgen.cli_studio import outside_voice, voice_choice
from ccgen.cli_tasks import Unusable, accept_terms, refuse_licence, run_bodies
from ccgen.config.defaults import DubbingDefaults
from ccgen.config.voices import voice_by_key
from ccgen.core import jobs
from ccgen.core.tasks.configs import SPEECH_EXTS
from ccgen.core.text_language import decode_text, guess_language
from ccgen.core.voice_library import LIBRARY_PREFIX, VoiceLibrary
from ccgen.utils.model_needs import speech_needs

# `--lines -`: another program writes the lines as it needs them.
STDIN = "-"
_LANGUAGES = frozenset(code for _, code in DubbingDefaults.LANGUAGES)


class _Line(NamedTuple):
    """One text to speak: what to call it in messages, its words, and its sound file."""

    name: str
    text: str
    path: str


def run_speak(args: argparse.Namespace, settings: dict[str, Any], console: Console) -> int:
    """Speak a text into one file, or every line of a file into its own."""
    settings = accept_terms(args.accept_terms, settings, console)
    settings = {**settings, "dubbing": {**(settings.get("dubbing") or {}), **chosen_options(args)}}
    piped = args.lines == STDIN
    lines = [] if piped else _lines(args)
    if piped:
        _check_lines_options(args)
    voice = voice_choice(args.voice)
    if voice in (DubbingDefaults.VOICE_AUTO, DubbingDefaults.VOICE_ORIGINAL):
        raise UsageError("A text has no original speaker. Use stock, a saved voice, or a voice's key.")
    if voice.startswith(LIBRARY_PREFIX):
        outside_voice(voice)
    language = args.speech_language or _language_of(voice, " ".join(line.text for line in lines))

    def body_of(line: _Line) -> dict[str, Any]:
        """The line's job, checked. Raises ValueError with what to change."""
        body = jobs.speak_job(line.text, voice, language, settings, line.path, input_path=line.name,
                              existing=EXISTING[args.existing])
        body |= {"profile": args.profile} if args.profile else {}
        parse_task_config(body)
        problem = jobs.script_problem(line.text, language)
        if problem:
            console.note("warning", f"{line.name}: {problem}", input=line.name, message=problem)
        return body

    try:
        # The voice and the language are checked before the first line is waited for.
        trial = jobs.speak_job("a", voice, language, settings, "a.wav")
        parse_task_config(trial)
    except ValueError as error:
        raise UsageError(str(error)) from error
    refuse_licence(speech_needs(trial["voice"], language, settings)["licence"])
    if piped:
        return run_bodies(args, "speak", _piped(args, body_of), console)
    bodies: list[Any] = []
    for line in lines:
        try:
            bodies.append(body_of(line))
        except ValueError as error:
            raise UsageError(f"{line.name}: {error}" if args.lines else str(error)) from error
    return run_bodies(args, "speak", bodies, console)


def _piped(args: argparse.Namespace, body_of: Callable[[_Line], dict[str, Any]]) -> Iterator[Any]:
    """The jobs of the lines another program writes to standard input, each as soon as it is there. A
    line that can't be spoken is reported, and the next one is waited for."""
    number = 0
    for raw in sys.stdin.buffer:
        content = raw.decode("utf-8", errors="replace").strip().removeprefix("\ufeff")
        if not content:
            continue
        number += 1
        name = f"{number:03d}"
        try:
            text, out = _row(json.loads(content)) if content.startswith("{") else (content, None)
            name = out or name
            line = _line(args, number, text, name)
            name = line.name
            yield body_of(line)
        except (ValueError, UsageError) as error:
            yield Unusable(name, str(error))


def _language_of(voice: str, text: str) -> str:
    """The voice's own language, or for the best stock voice the text's."""
    stock = voice_by_key(voice)
    if stock is not None:
        return stock.language
    language = VoiceLibrary().get(voice).language if voice.startswith(LIBRARY_PREFIX) else guess_language(text)
    if language not in _LANGUAGES:
        raise UsageError("Name the language to speak with --to.")
    return language


def _lines(args: argparse.Namespace) -> list[_Line]:
    """What to speak, from the command line or a file. Raises UsageError when that isn't clear."""
    if sum(given is not None for given in (args.text, args.text_file, args.lines)) != 1:
        raise UsageError("Give a text in quotes, --text-file FILE, or --lines FILE.")
    if args.lines is None:
        if not args.out:
            raise UsageError("Name the sound file to write with --out, such as --out line.wav.")
        if args.output_dir:
            raise UsageError("--output-dir goes with --lines. Name the one file with --out.")
        text = args.text if args.text is not None else _read(args.text_file)
        return [_Line(os.path.basename(args.out), text, os.path.abspath(args.out))]
    _check_lines_options(args)
    rows = _rows(args.lines)
    if not rows:
        raise UsageError(f"There's no line to speak in {args.lines}.")
    width = max(3, len(str(len(rows))))
    lines = [_line(args, number, text, name or f"{number:0{width}d}") for number, (text, name) in enumerate(rows, 1)]
    paths = [os.path.normcase(line.path) for line in lines]
    twice = next((line.name for line, path in zip(lines, paths) if paths.count(path) > 1), None)
    if twice:
        raise UsageError(f"Two lines would write {twice}. Give each its own name.")
    return lines


def _check_lines_options(args: argparse.Namespace) -> None:
    if args.text is not None or args.text_file is not None:
        raise UsageError("Give a text in quotes, --text-file FILE, or --lines FILE.")
    if args.out or not args.output_dir:
        raise UsageError("--lines writes a file for every line: name their folder with --output-dir.")


def _line(args: argparse.Namespace, number: int, text: str, name: str) -> _Line:
    """A line and its sound file, which has to be inside --output-dir."""
    folder = os.path.abspath(args.output_dir)
    if os.path.splitext(name)[1].lower() not in SPEECH_EXTS:
        name = f"{name}.{args.format}"
    path = os.path.normpath(os.path.join(folder, name))
    if not path.startswith(os.path.join(folder, "")):
        raise UsageError(f"Line {number}: {name} isn't inside {args.output_dir}.")
    return _Line(name, text, path)


def _row(row: Any) -> tuple[str, Optional[str]]:
    """A text and the name of its sound file, from one item of JSON. Raises ValueError."""
    row = {"text": row} if isinstance(row, str) else row
    if not isinstance(row, dict) or not isinstance(row.get("text"), str) or not isinstance(row.get("out", ""), str):
        raise ValueError('Give a text, or an object with "text" and, if you like, "out".')
    return row["text"], row.get("out") or None


def _rows(path: str) -> list[tuple[str, Optional[str]]]:
    """The texts of a lines file, each with the name of its sound file when the file gives one."""
    content = _read(path)
    if os.path.splitext(path)[1].lower() != ".json":
        return [(line.strip(), None) for line in content.splitlines() if line.strip()]
    try:
        data = json.loads(content)
    except ValueError as error:
        raise UsageError(f"{path} isn't valid JSON: {error}") from error
    if not isinstance(data, list):
        raise UsageError(f'{path} must hold a list, such as ["One line.", {{"text": "Another.", "out": "b.wav"}}].')
    rows: list[tuple[str, Optional[str]]] = []
    for number, row in enumerate(data, 1):
        try:
            rows.append(_row(row))
        except ValueError as error:
            raise UsageError(f"{path}, item {number}: {error}") from error
    return rows


def _read(path: str) -> str:
    try:
        with open(path, "rb") as fh:
            return decode_text(fh.read())
    except (OSError, ValueError) as error:
        raise UsageError(f"{path} can't be read: {error}") from error
