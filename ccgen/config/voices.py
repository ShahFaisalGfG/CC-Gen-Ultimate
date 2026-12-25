# voices.py - dubbing voices for the speech engines and how a mode resolves to one
#
# OmniVoice, ZONOS3-Mini, and XTTS-v2 clone the original speaker, so each has one "voice" per language it can
# speak. Kokoro and Piper ship fixed voices, listed in small catalog snapshots bundled under
# ccgen/assets (Piper from rhasspy/piper-voices voices.json, Kokoro from hexgrad/Kokoro-82M
# VOICES.md; the files record their source URLs). Catalog rows outside the app's dubbing languages are skipped.
# Each Piper row also names its upstream MODEL_CARD ("card"), kept for provenance only.

import json
from dataclasses import dataclass
from typing import Optional, Sequence

from ccgen.config.defaults import DubbingDefaults
from ccgen.utils.helpers import resource_path

ENGINE_OMNIVOICE = DubbingDefaults.MODE_OMNIVOICE
ENGINE_ZONOS = DubbingDefaults.MODE_ZONOS
ENGINE_XTTS = DubbingDefaults.MODE_XTTS
ENGINE_KOKORO = DubbingDefaults.MODE_KOKORO
ENGINE_PIPER = DubbingDefaults.MODE_PIPER
ENGINES = (ENGINE_OMNIVOICE, ENGINE_ZONOS, ENGINE_XTTS, ENGINE_KOKORO, ENGINE_PIPER)
CLONING_ENGINES = frozenset({ENGINE_OMNIVOICE, ENGINE_ZONOS, ENGINE_XTTS})
ENGINE_LABELS = {
    ENGINE_OMNIVOICE: "OmniVoice", ENGINE_ZONOS: "ZONOS3-Mini", ENGINE_XTTS: "XTTS-v2", ENGINE_KOKORO: "Kokoro", ENGINE_PIPER: "Piper",
}

# OmniVoice language ids for every dubbing language (it knows 600+). Arabic is Standard Arabic,
# "arb"; OmniVoice's table has no plain "ar".
OMNIVOICE_LANGUAGES: dict[str, str] = {
    "ar": "arb", "de": "de", "en": "en", "es": "es", "fr": "fr", "hi": "hi", "ja": "ja", "ko": "ko",
    "pt": "pt", "ru": "ru", "tr": "tr", "ur": "ur", "zh": "zh",
}

# ZONOS3-Mini speaks 43 languages, every dubbing language among them, by the same codes.
ZONOS_LANGUAGES: dict[str, str] = {code: code for _, code in DubbingDefaults.LANGUAGES}
# These it speaks clearly only in the voice of somebody recorded in the same language. With English
# voices 1 to 3 of 5 lines were garbled or broke off, and no setting of the model cured that
# (measured on 2026-12-25); its other languages lost none.
_ZONOS_NATIVE_VOICES_ONLY = frozenset({"ar", "hi", "ja", "ko", "ur", "zh"})

# Languages XTTS-v2 was trained on, mapped to the codes its tokenizer expects.
XTTS_LANGUAGES: dict[str, str] = {
    "en": "en", "es": "es", "fr": "fr", "de": "de", "it": "it", "pt": "pt", "pl": "pl",
    "tr": "tr", "ru": "ru", "nl": "nl", "cs": "cs", "ar": "ar", "zh": "zh-cn", "ja": "ja",
    "hu": "hu", "ko": "ko", "hi": "hi",
}
# What a stock voice may be used for, from its licence: Kokoro's voices are Apache-2.0, and each
# Piper voice's own model card says (read on 2026-12-24). A Piper voice tuned from one that forbids
# commercial use counts as personal, and one whose card doesn't settle it as unclear.
USE_ANY = "any"
USE_PERSONAL = "personal"
USE_UNCLEAR = "unclear"
USE_LABELS = {USE_ANY: "Any use", USE_PERSONAL: "Personal use only", USE_UNCLEAR: "Check its licence"}
_USE_ORDER = (USE_ANY, USE_UNCLEAR, USE_PERSONAL)
KOKORO_LICENCE_URL = "https://huggingface.co/hexgrad/Kokoro-82M"
PIPER_CARD_URL = "https://huggingface.co/rhasspy/piper-voices/blob/main/{path}/MODEL_CARD"
# The Kokoro catalog names French differently from the eSpeak voice Kokoro pronounces with;
# eSpeak rejects "fr" and needs this name instead.
_ESPEAK_LOCALES = {"fr": "fr-fr"}
# Japanese and Chinese stock voices need phonemizers the app doesn't ship: through eSpeak, which
# reads kanji and hanzi as "Japanese letter" and "Chinese letter", the benchmark heard almost
# nothing of Kokoro's right (Japanese: every line failed; Chinese: 80%), and Piper's need
# pyopenjtalk, or unicode_rbnf and a g2pW model downloaded on first use. Those languages are
# dubbed with voice cloning, which the benchmark heard almost as well as native speakers.
_CLONING_ONLY = frozenset({"ja", "zh"})
_PIPER_QUALITIES = {"x_low": "lowest"}
# Kokoro voice grades from VOICES.md, best first; "unrated" voices sort after graded ones.
_GRADE_ORDER = ["A", "A-", "B+", "B", "B-", "C+", "C", "C-", "D+", "D", "D-", "F+", "F", "unrated"]

_PREFERRED_PIPER = {
    "ar": "ar_JO-kareem-medium",
    "de": "de_DE-thorsten-medium",
    "en": "en_US-lessac-medium",
    "es": "es_ES-davefx-medium",
    "fr": "fr_FR-siwis-medium",
    "hi": "hi_IN-pratham-medium",
    "pt": "pt_BR-faber-medium",
    "ru": "ru_RU-denis-medium",
    "tr": "tr_TR-dfki-medium",
    "ur": "ur_PK-aegis_female-medium",
}


@dataclass(frozen=True)
class VoiceOption:
    """One voice an engine can dub with."""

    engine: str
    voice_id: str
    language: str
    label: str
    # Piper: folder inside rhasspy/piper-voices. The others: the language's code there.
    model_path: str = ""
    locale: str = ""
    approx_size_bytes: int = 0
    grade: str = ""
    # What the voice's licence allows: USE_ANY, USE_PERSONAL, or USE_UNCLEAR.
    use: str = USE_ANY

    @property
    def key(self) -> str:
        """Stable identifier used in settings and job configs, e.g. "piper:ur_PK-fasih-medium"."""
        return f"{self.engine}:{self.voice_id}"

    @property
    def name(self) -> str:
        """The voice's own name: "Heart" for af_heart, "Reza Ibrahim" for en_US-reza_ibrahim-medium."""
        part = self.voice_id.split("-")[1] if self.engine == ENGINE_PIPER else self.voice_id.partition("_")[2]
        return " ".join(word[:1].upper() + word[1:] for word in part.split("_"))

    @property
    def detail(self) -> str:
        """What sets the voice apart: "American English, female" or "English (US), medium quality"."""
        spoken = self.label.partition(" - ")[0]
        if self.engine == ENGINE_PIPER:
            region, _, quality = self.voice_id.split("-")
            return f"{spoken.partition(' (')[0]} ({region[3:]}), {_PIPER_QUALITIES.get(quality, quality)} quality"
        return spoken + {"f": ", female", "m": ", male"}.get(voice_gender(self), "")


def _load_catalogs() -> tuple[VoiceOption, ...]:
    """Read the bundled Piper and Kokoro catalogs, keeping the dubbing languages they can speak."""
    languages = {code for _, code in DubbingDefaults.LANGUAGES} - _CLONING_ONLY
    voices: list[VoiceOption] = []
    with open(resource_path("ccgen/assets/piper_voices.json"), encoding="utf-8") as fh:
        for row in json.load(fh)["voices"]:
            if row["language"] in languages:
                voices.append(VoiceOption(
                    engine=ENGINE_PIPER, voice_id=row["id"], language=row["language"],
                    label=row["label"], model_path=row["model_path"],
                    approx_size_bytes=row.get("approx_size_bytes", 0), use=row.get("use", USE_UNCLEAR),
                ))
    with open(resource_path("ccgen/assets/kokoro_voices.json"), encoding="utf-8") as fh:
        rows = sorted(json.load(fh)["voices"], key=lambda r: _GRADE_ORDER.index(r.get("grade", "unrated")))
        for row in rows:
            if row["language"] in languages:
                grade = row.get("grade", "unrated")
                voices.append(VoiceOption(
                    engine=ENGINE_KOKORO, voice_id=row["id"], language=row["language"],
                    label=f"{row['label']} (grade {grade})" if grade != "unrated" else row["label"],
                    locale=_ESPEAK_LOCALES.get(row["locale"]) or row["locale"], grade=grade,
                ))
    return tuple(voices)


VOICES = _load_catalogs()


_CLONING_LANGUAGES = {
    ENGINE_OMNIVOICE: OMNIVOICE_LANGUAGES, ENGINE_ZONOS: ZONOS_LANGUAGES, ENGINE_XTTS: XTTS_LANGUAGES,
}


def cloning_voice(engine: str, language: str) -> VoiceOption:
    """The pseudo-voice that clones the original speaker in one language."""
    return VoiceOption(
        engine=engine, voice_id="clone", language=language,
        label="Clone the original speaker", model_path=_CLONING_LANGUAGES[engine][language],
    )


def xtts_voice(language: str) -> VoiceOption:
    """The cloning pseudo-voice for one XTTS language."""
    return cloning_voice(ENGINE_XTTS, language)


def engine_supports(engine: str, language: str) -> bool:
    """True when `engine` can speak `language`."""
    if engine in _CLONING_LANGUAGES:
        return language in _CLONING_LANGUAGES[engine]
    return any(v.engine == engine and v.language == language for v in VOICES)


def voices_for(engine: str, language: str) -> list[VoiceOption]:
    """Voices `engine` offers for `language`, best first."""
    if engine in _CLONING_LANGUAGES:
        return [cloning_voice(engine, language)] if engine_supports(engine, language) else []
    voices = [v for v in VOICES if v.engine == engine and v.language == language]
    preferred = _PREFERRED_PIPER.get(language) if engine == ENGINE_PIPER else None
    return sorted(voices, key=lambda v: v.voice_id != preferred)


def stock_voices(language: Optional[str] = None) -> list[VoiceOption]:
    """The stock voices of one language, or of all: Kokoro's first, then those free for any use."""
    voices = (v for v in VOICES if language is None or v.language == language)
    return sorted(voices, key=lambda v: (v.language, v.engine != ENGINE_KOKORO, _USE_ORDER.index(v.use)))


def voice_by_key(key: str) -> Optional[VoiceOption]:
    """Look a Kokoro or Piper voice up by its key; None when the catalog has no such voice."""
    return next((v for v in VOICES if v.key == key), None)


# Voices of speakers lower than this are matched with men's stock voices, higher ones with women's.
_LOW_VOICE_HZ = 160.0


def distinct_voices(
    engine: str, language: str, pitches: Sequence[Optional[float]], taken: frozenset[str] | set[str] = frozenset(),
) -> list[VoiceOption]:
    """A different stock voice for each speaker, as close as the catalog allows to how high they
    speak (`pitches`, in Hz, None when unknown). Voices repeat only when the engine has too few."""
    voices = voices_for(engine, language)
    used = set(taken)
    chosen: list[VoiceOption] = []
    for pitch in pitches:
        free = [v for v in voices if v.key not in used] or voices
        wanted = "" if pitch is None else ("m" if pitch < _LOW_VOICE_HZ else "f")
        voice = next((v for v in free if wanted and voice_gender(v) == wanted), free[0])
        used.add(voice.key)
        chosen.append(voice)
    return chosen


def voice_gender(voice: VoiceOption) -> str:
    """"f" or "m" when a stock voice's name tells, "" otherwise (Kokoro ids start like "af_")."""
    if voice.engine == ENGINE_KOKORO and voice.voice_id[1:2] in ("f", "m"):
        return voice.voice_id[1]
    name = voice.voice_id.lower()
    return "f" if "female" in name else "m" if "male" in name else ""


def _unspoken(language: str, mode: str) -> str:
    """Why no voice can dub `language` in `mode`, and what would."""
    if mode in CLONING_ENGINES and engine_supports(mode, language):
        return (f"{ENGINE_LABELS[mode]} needs the original recording or a voice recording to clone: "
                f"no stock voice speaks '{language}'.")
    cloner = next((e for e in ENGINES if e in CLONING_ENGINES and engine_supports(e, language)), None)
    if cloner is not None:
        return f"{ENGINE_LABELS[mode]} can't speak '{language}'; choose voice cloning ({ENGINE_LABELS[cloner]})."
    return f"No dubbing voice speaks '{language}'."


def foreign_voice_note(engine: str, language: str) -> Optional[str]:
    """What to tell the user when `engine` may be unclear in `language` with a voice recorded in another one."""
    if engine != ENGINE_ZONOS or language not in _ZONOS_NATIVE_VOICES_ONLY:
        return None
    return (f"{ENGINE_LABELS[engine]} can be unclear in {_language_name(language)} with a voice recorded in another "
            "language. Listen to the result.")


def _language_name(code: str) -> str:
    """"Urdu" for "ur"."""
    return next(name for name, language in DubbingDefaults.LANGUAGES if language == code)


def resolve_voice(
    language: str,
    mode: str,
    voice_key: str = DubbingDefaults.VOICE_AUTO,
    can_clone: bool = True,
    foreign: bool = False,
) -> tuple[VoiceOption, Optional[str]]:
    """Choose the voice to dub `language` with, and a warning when it isn't the requested one.

    The requested mode wins whenever it can speak the language (and, for a cloning engine, a
    reference recording exists to clone). Otherwise the first stock-voice engine (Kokoro, then
    Piper) that speaks it is used; a fallback never switches to the other cloning engine, whose
    licence the user may not have accepted. Raises ValueError when no engine speaks the language
    or a named voice is for another one.

    `foreign` says that the voice to clone speaks another language in its recording. Where that
    makes the engine unclear, a stock voice as free to use takes over, if there is one.
    """
    def usable(engine: str) -> bool:
        return engine_supports(engine, language) and (engine not in CLONING_ENGINES or can_clone)

    if foreign and can_clone and (note := foreign_voice_note(mode, language)):
        free = next((v for v in stock_voices(language) if v.use == USE_ANY), None)
        if free is None:
            return cloning_voice(mode, language), note
        return free, (f"{ENGINE_LABELS[mode]} can't copy a voice from another language into {_language_name(language)} "
                      f"clearly, so {ENGINE_LABELS[free.engine]} was used instead.")
    fallbacks = (e for e in ENGINES if e not in CLONING_ENGINES and usable(e))
    engine = mode if usable(mode) else next(fallbacks, None)
    if engine is None:
        raise ValueError(_unspoken(language, mode))
    warning = None
    if engine != mode:
        reason = "has no original voice to clone" if mode in CLONING_ENGINES and engine_supports(mode, language) \
            else f"can't speak '{language}'"
        warning = f"{ENGINE_LABELS[mode]} {reason}, so {ENGINE_LABELS[engine]} was used instead."
    if engine == mode and voice_key != DubbingDefaults.VOICE_AUTO and engine not in CLONING_ENGINES:
        voice = voice_by_key(voice_key)
        if voice is None or voice.engine != engine:
            raise ValueError(f"Unknown {ENGINE_LABELS[engine]} voice: {voice_key}.")
        if voice.language != language:
            raise ValueError(f"The voice {voice.label} speaks '{voice.language}', not '{language}'.")
        return voice, warning
    return voices_for(engine, language)[0], warning
