# app_dirs.py - where the app keeps its own work: projects and the user's saved voices
#
# Installed, both live in the app's local folder (%LOCALAPPDATA%\CC-Gen-Ultimate, or on Linux
# ~/.local/share/CC-Gen-Ultimate), which stays on this PC (they can be large). From source they live in
# the repository's build/local folder.

import os
import sys

from ccgen.config.defaults import AppInfo
from ccgen.system import local_folder


def local_data_dir() -> str:
    """The folder for data that stays on this PC."""
    if getattr(sys, "frozen", False):
        return local_folder(AppInfo.APP_NAME)
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(os.path.dirname(os.path.dirname(here)), "build", "local")


def projects_dir() -> str:
    """Where projects are saved, one folder each."""
    return os.path.join(local_data_dir(), "projects")


def saved_voices_dir() -> str:
    """Where the user's saved voices are, one folder each (downloaded voices live elsewhere)."""
    return os.path.join(local_data_dir(), "my-voices")


def work_notes_dir() -> str:
    """Where runs note the work files they have open (see leftovers.py)."""
    return os.path.join(local_data_dir(), "in-use")


def speaking_dir() -> str:
    """Where the Speak page keeps its text and what was spoken of it."""
    return os.path.join(local_data_dir(), "speaking")


def voice_samples_dir() -> str:
    """Where the stock voices' spoken samples are kept once they were played."""
    return os.path.join(local_data_dir(), "voice-samples")
