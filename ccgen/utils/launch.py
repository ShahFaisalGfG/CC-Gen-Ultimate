# launch.py - what one start of the app asks for: the files it was given and what to make of them
#
# Explorer's menu, "Open with", a shortcut, or a drop on the exe start CC-Gen-Ultimate with file
# paths, and the menu names the goal first (`--tab translate`; the names date from the app's tabs,
# and installed menus keep using them). A later start hands its request to the open window
# (single_instance.py), which takes it the same way as the first start's own.
#
# Standard library only.

from __future__ import annotations

import json
import logging
import os
from collections.abc import Sequence
from dataclasses import dataclass

# The goal on Home (ccgen/core/projects.py) each name chooses; "workflow" opens the Workflow page.
TAB_GOALS = {"generate": "captions", "translate": "translate", "transliterate": "transliterate", "dub": "dub"}
WORKFLOW_TAB = "workflow"
TAB_KEYS = (*TAB_GOALS, WORKFLOW_TAB)
_TAB_FLAG = "--tab"

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class LaunchRequest:
    """One start of the app: the tab it names ("" for none) and the paths it was given."""

    tab: str = ""
    paths: tuple[str, ...] = ()

    def encode(self) -> bytes:
        """The request as one line of JSON (json.dumps escapes any newline inside a path)."""
        return json.dumps({"tab": self.tab, "paths": list(self.paths)}).encode("utf-8") + b"\n"

    @classmethod
    def decode(cls, line: bytes) -> LaunchRequest:
        """Parse a line written by encode(); raises ValueError for anything else.

        A tab this copy doesn't know becomes "", so the files still join the queue.
        """
        payload = json.loads(line)
        if not isinstance(payload, dict):
            raise ValueError("the message is not a JSON object")
        tab, paths = payload.get("tab", ""), payload.get("paths", [])
        if not (isinstance(tab, str) and isinstance(paths, list) and all(isinstance(p, str) for p in paths)):
            raise ValueError("the message has fields of the wrong type")
        return cls(tab if tab in TAB_KEYS else "", tuple(paths))


def parse_arguments(arguments: Sequence[str]) -> LaunchRequest:
    """The request in a command line (without the program): `--tab KEY` and the paths that exist.

    Paths become absolute, since the open window that may take them runs in another folder.
    """
    tab = ""
    paths: list[str] = []
    values = iter(arguments)
    for argument in values:
        if argument == _TAB_FLAG or argument.startswith(_TAB_FLAG + "="):
            name = argument.partition("=")[2] if "=" in argument else next(values, "")
            tab = _known_tab(name) or tab
        elif os.path.exists(argument):
            paths.append(os.path.abspath(argument))
        else:
            _log.info("Ignored a command-line argument that isn't an existing file or folder: %s", argument)
    return LaunchRequest(tab, tuple(paths))


def _known_tab(name: str) -> str:
    """The tab key `name` names (any case), or "" (logged) when no tab has that name."""
    key = name.strip().lower()
    if key in TAB_KEYS:
        return key
    _log.warning("Ignored --tab %r; the tabs are %s", name, ", ".join(TAB_KEYS))
    return ""
