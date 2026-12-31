# licences.py - models whose licence must be accepted once before they run
#
# These models allow non-commercial use only. The app shows each licence once (the
# ModelTermsDialog) and records the answer in settings; tasks that would run an unaccepted model
# are held back with the blocker message. Automatic choices are resolved first (see profiles.py),
# so a profile that picks one of these models asks for its licence too.

from dataclasses import asdict, dataclass
from typing import Any, Iterable

from ccgen.config.defaults import DubbingDefaults
from ccgen.config.translation_models import ENGINE_NLLB, NLLB_TERMS_SETTING
from ccgen.config.voices import ENGINE_LABELS, USE_ANY, USE_PERSONAL, VoiceOption

# What speech may be used for when its engine forbids commercial use; stock voices have USE_* of their own.
USE_NON_COMMERCIAL = "non-commercial"


@dataclass(frozen=True)
class ModelTerms:
    """The licence notice for one model and where its acceptance is saved."""

    key: str
    setting: str
    title: str
    body: str
    note: str
    url: str
    site: str
    blocker: str


_FREE_VOICES = ("Only clone voices you have permission to use. ZONOS3-Mini also clones voices, and Kokoro has ready-made "
                "ones; both allow any use. Each Piper voice has its own licence.")

TERMS: dict[str, ModelTerms] = {
    ENGINE_NLLB: ModelTerms(
        key=ENGINE_NLLB, setting=f"translation.{NLLB_TERMS_SETTING}", title="NLLB-200 licence",
        body="The NLLB-200 translation model by Meta is released under the Creative Commons Attribution-"
             "NonCommercial 4.0 licence. It allows personal, research, and other non-commercial use of the "
             "model. Commercial use isn't allowed.",
        note="OPUS-MT, MADLAD-400, and Argos Translate have no such limits.",
        url="https://creativecommons.org/licenses/by-nc/4.0/", site="creativecommons.org",
        blocker="Accept the NLLB-200 licence to translate this language pair.",
    ),
    DubbingDefaults.MODE_OMNIVOICE: ModelTerms(
        key=DubbingDefaults.MODE_OMNIVOICE, setting="dubbing.omnivoice_terms_accepted", title="OmniVoice licence",
        body="Voice cloning uses the OmniVoice model by k2-fsa, released under the Creative Commons Attribution-"
             "NonCommercial licence. It allows personal, research, and other non-commercial use of the model "
             "and of the audio it creates. Commercial use isn't allowed. Its audio codec is built with Higgs "
             "Materials licensed from Boson AI USA, Inc. under the Boson Higgs Audio 2 Community License, based "
             "on Meta Llama 3 (Copyright Meta Platforms, Inc.), and follows the Llama 3 Acceptable Use Policy.",
        note=_FREE_VOICES,
        url="https://huggingface.co/k2-fsa/OmniVoice", site="huggingface.co/k2-fsa/OmniVoice",
        blocker="Accept the OmniVoice licence to use voice cloning.",
    ),
    DubbingDefaults.MODE_XTTS: ModelTerms(
        key=DubbingDefaults.MODE_XTTS, setting="dubbing.xtts_terms_accepted", title="XTTS-v2 licence",
        body="Voice cloning uses the XTTS-v2 model by Coqui, released under the Coqui Public Model License. "
             "It allows personal, research, and other non-commercial use of the model and of the audio it "
             "creates. Commercial use needs a separate licence.",
        note=_FREE_VOICES,
        url="https://coqui.ai/cpml", site="coqui.ai/cpml",
        blocker="Accept the XTTS-v2 licence to use voice cloning.",
    ),
}


def use_of(voice: VoiceOption) -> str:
    """What the speech of a voice may be used for: "any", "non-commercial", "personal", or "unclear"."""
    return USE_NON_COMMERCIAL if voice.engine in TERMS else voice.use


def use_note(voice: VoiceOption) -> str:
    """The same in plain words ("" when any use is allowed)."""
    use = use_of(voice)
    if use == USE_ANY:
        return ""
    if use == USE_NON_COMMERCIAL:
        return non_commercial_note([voice.engine])
    if use == USE_PERSONAL:
        return f"{voice.name}'s licence allows personal use only. Don't sell or advertise with this speech."
    return f"{voice.name}'s licence doesn't say clearly what its speech may be used for. Read it before any commercial use."


def non_commercial_note(engines: Iterable[str]) -> str:
    """What to know about speech made with these cloning engines ("" when all of them allow any use)."""
    names = " and ".join(ENGINE_LABELS[engine] for engine in engines if engine in TERMS and engine in ENGINE_LABELS)
    return f"Speech made with {names} is for non-commercial use only. ZONOS3-Mini speaks for any use." if names else ""


def accepted(settings: dict[str, Any], key: str) -> bool:
    """True when `key` needs no licence or its licence was accepted."""
    terms = TERMS.get(key)
    if terms is None:
        return True
    section, name = terms.setting.split(".")
    return bool(settings.get(section, {}).get(name))


def pending(settings: dict[str, Any], keys: Iterable[str]) -> str:
    """The first of `keys` whose licence still has to be accepted, or ""."""
    return next((key for key in keys if not accepted(settings, key)), "")


def blocker(settings: dict[str, Any], keys: Iterable[str]) -> str:
    """Why a task can't start yet because of an unaccepted licence, or ""."""
    key = pending(settings, keys)
    return TERMS[key].blocker if key else ""


def terms_dict(key: str) -> dict[str, str]:
    """A licence notice as plain values for the QML dialog ({} for an unknown key)."""
    terms = TERMS.get(key)
    return asdict(terms) if terms else {}
