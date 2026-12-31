# cast.py - several voices in one dub: each speaker is spoken by their own engine and voice
#
# A dub asks one engine for every line. When speakers have voices from different engines (one
# cloned, another a stock voice), a Cast stands in for that engine and passes each line on.

from dataclasses import dataclass
from typing import Optional

import numpy as np

from ccgen.engines.speech.base import CloningEngine, ProgressCb, SpeechEngine, StatusCb


@dataclass(frozen=True)
class Role:
    """Who speaks for one speaker: an engine, the speaker's number in it, and a fingerprint of the
    voice, which changes whenever its lines have to be spoken again."""

    engine: SpeechEngine
    number: int
    fingerprint: str


class Cast(SpeechEngine):
    """Speaks each line with the voice given to its speaker."""

    def __init__(self, roles: dict[int, Role]) -> None:
        if not roles:
            raise ValueError("A dub needs at least one voice.")
        first = next(iter(roles.values())).engine
        super().__init__(first.voice, first._device_preference)
        self.roles = roles
        labels = dict.fromkeys(role.engine.device_label for role in roles.values() if role.engine.device_label)
        self.device_label = " and ".join(labels)

    def load(self, status_cb: StatusCb = None, progress_cb: ProgressCb = None) -> None:
        """Nothing to do: every role's engine is loaded when it is cast."""

    def synthesize(self, text: str, speed: float = 1.0, speaker: int = 0) -> tuple[np.ndarray, int]:
        """Speak `text` in the speaker's voice."""
        role = self.roles[speaker]
        result = role.engine.synthesize(text, speed, role.number)
        self.last_line_capped = role.engine.last_line_capped
        return result

    def retime(self, text: str, speed: float, speaker: int = 0) -> tuple[np.ndarray, int]:
        """Speak the last line again at another speed."""
        role = self.roles[speaker]
        return role.engine.retime(text, speed, role.number)

    def natural_seconds(self, text: str, speaker: int = 0) -> Optional[float]:
        """How long the speaker's engine expects the line to take, when it can tell."""
        role = self.roles[speaker]
        return role.engine.natural_seconds(text, role.number)

    def needs_check(self, speaker: int = 0) -> bool:
        """True when the speaker's lines have to be heard back."""
        role = self.roles[speaker]
        return role.engine.needs_check(role.number)

    def lines_at_once(self, speaker: int = 0) -> int:
        """How many lines to speak at the same time: what every voice in the cast can do."""
        return min(role.engine.lines_at_once(role.number) for role in self.roles.values())

    def clones(self, speaker: int = 0) -> bool:
        """True when the speaker's voice imitates a person."""
        return isinstance(self.roles[speaker].engine, CloningEngine)

    def fingerprint(self, speaker: int = 0) -> str:
        """Identifies the speaker's voice in saved lines."""
        return self.roles[speaker].fingerprint
