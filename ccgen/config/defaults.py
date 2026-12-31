# defaults.py - application defaults and supported options for CC-Gen-Ultimate

import sys
from typing import Any


class AppInfo:
    """Application metadata."""

    APP_NAME = "CC-Gen-Ultimate"
    CLI_NAME = "ccgen"
    APP_VERSION = "1.0.0"
    APP_AUTHOR = "Shah Faisal"
    APP_DESCRIPTION = "Offline subtitle generation, translation, transliteration, and dubbing"


class UpdateInfo:
    """Where updates come from, and the keys that sign them (scripts/sign_update.py)."""

    REPO_URL = "https://github.com/ShahFaisalGfG/CC-Gen-Ultimate"
    PRIVACY_URL = f"{REPO_URL}/blob/main/PRIVACY.md"
    LICENSES_URL = f"{REPO_URL}/blob/main/THIRD_PARTY_NOTICES.md"
    ISSUES_URL = f"{REPO_URL}/issues/new"
    # The public half of each release signing key, exactly as `openssl ec -pubout` prints it. The
    # release workflow refuses to sign with a key that is not listed here. A release signed with
    # the current key can add the next one, so the key can be replaced without breaking updates.
    # The private half is kept in Doppler (project cc-gen-ultimate, config prd) and copied to the
    # UPDATE_SIGNING_KEY Actions secret.
    PUBLIC_KEYS: tuple[str, ...] = (
        """-----BEGIN PUBLIC KEY-----
MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAE4Ref0MVuNXKUIripb/juQCmGQBxp
k1/rvNKMB9DT9k8Dk845EOg2ZxmVISIr79ts5T/SS/IwKFP3DDIVLE9qdA==
-----END PUBLIC KEY-----
""",
    )


class UpdateDefaults:
    """Default update preferences: check once a day, install in the background, and wait on a
    metered connection."""

    AUTO_CHECK = True
    AUTO_INSTALL = True
    # Off: on mobile data or another limited connection, automatic downloads wait until it ends.
    ALLOW_METERED = False


# A model choice that the performance profile resolves (see ccgen/config/profiles.py).
AUTO = "auto"
# Version of the settings file layout; ccgen/utils/settings.py migrates older files.
SETTINGS_VERSION = 3


class ProfileDefaults:
    """Performance profile settings; the profiles themselves are listed in profiles.py."""

    # "" until the hardware has been detected on this PC.
    DEFAULT_PROFILE = ""
    # Keep the PC responsive: models running on the processor leave one of its threads free.
    KEEP_RESPONSIVE = True


class ModelDefaults:
    """Whisper model selection defaults."""

    DEFAULT_MODEL = AUTO
    SUPPORTED_MODELS = ["tiny", "base", "small", "medium", "large-v3-turbo", "large-v3"]
    MODEL_SIZES_MB: dict[str, int] = {
        "tiny": 75,
        "base": 145,
        "small": 466,
        "medium": 1500,
        "large-v3-turbo": 1620,
        "large-v3": 3000,
    }
    MODEL_NOTES: dict[str, str] = {
        "tiny": "fastest, rough drafts",
        "base": "fast, good for clear speech",
        "small": "balanced speed and accuracy",
        "medium": "accurate, slow on CPU",
        "large-v3-turbo": "near-best accuracy, much faster than large",
        "large-v3": "best accuracy, slowest",
    }


class ModelRepos:
    """Hugging Face repo ids for every downloadable model.

    Shared by the engines that load them, the cache-status checks, and the Manage Models catalog,
    so adding a model means editing this one place.
    """

    WHISPER: dict[str, str] = {
        "tiny": "Systran/faster-whisper-tiny",
        "base": "Systran/faster-whisper-base",
        "small": "Systran/faster-whisper-small",
        "medium": "Systran/faster-whisper-medium",
        "large-v3-turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
        "large-v3": "Systran/faster-whisper-large-v3",
    }
    M2M100_TOKENIZER = "Mavkif/m2m100_rup_tokenizer_both"
    M2M100: dict[tuple[str, str], str] = {
        ("ur", "roman"): "Mavkif/m2m100_rup_ur_to_rur",
        ("roman", "ur"): "Mavkif/m2m100_rup_rur_to_ur",
    }
    REKHTA = "rekhtalabs/hi-2-ur-translit"
    PIPER_VOICES = "rhasspy/piper-voices"
    # Pinned so a re-uploaded checkpoint can never change voices between installs.
    XTTS = "coqui/XTTS-v2"
    XTTS_REVISION = "6c2b0d75eae4b7047358e3b6bd9325f857d43f77"
    XTTS_FILES = ("config.json", "model.pth", "vocab.json")
    XTTS_SIZE_BYTES = 1_868_294_705
    OMNIVOICE = "k2-fsa/OmniVoice"
    OMNIVOICE_REVISION = "c5fdb5ccb189668d56333f77ba2629f4cd7535f4"
    OMNIVOICE_FILES = (
        "config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json", "chat_template.jinja",
        "audio_tokenizer/config.json", "audio_tokenizer/model.safetensors", "audio_tokenizer/preprocessor_config.json",
    )
    OMNIVOICE_SIZE_BYTES = 3_267_458_000
    # ZONOS3-Mini (Apache-2.0) and the llama.cpp build that runs it: (name, size, sha256).
    ZONOS = "ggml-org/ZONOS3-Mini-GGUF"
    ZONOS_REVISION = "932e429e3c75b5eda8325bf9c21f6c3d2b3059e2"
    ZONOS_FILES = ("ZONOS3-Mini-Q8_0.gguf", "mmproj-ZONOS3-Mini-F32.gguf")
    ZONOS_SIZE_BYTES = 1_997_229_088
    LLAMA_RELEASE = "https://github.com/ggml-org/llama.cpp/releases/download/b13689"
    LLAMA_FILE = ("llama-b13689-bin-win-cpu-x64.zip", 27_771_354,
                  "31a6fbf02585597785f319d1b2a2a28e23af658fb9e9bd67637d7ce36463ed03") if sys.platform == "win32" else (
                  "llama-b13689-bin-ubuntu-x64.tar.gz", 24_821_379,
                  "f84fd92b0566fde76df8951272fa713927506731fb66cfcd00d5c975467a668f")
    # Speaker vectors that tell voices apart for the engines without a speaker encoder of their own.
    SPEAKER_VECTORS = "microsoft/wavlm-base-plus-sv"
    SPEAKER_VECTORS_REVISION = "feb593a6c23c1cc3d9510425c29b0a14d2b07b1e"
    SPEAKER_VECTORS_FILES = ("config.json", "preprocessor_config.json", "pytorch_model.bin")
    SPEAKER_VECTORS_SIZE_BYTES = 404_606_000
    # Tells whether the person who agrees to a voice's use outside the app is the one it came from.
    VOICE_PRINT = "Wespeaker/wespeaker-voxceleb-resnet34-LM"
    VOICE_PRINT_REVISION = "f0c48c298fd835726c27956a5d617bad7115627e"
    VOICE_PRINT_FILES = ("voxceleb_resnet34_LM.onnx",)
    VOICE_PRINT_SIZE_BYTES = 26_530_309
    # Bandit v2's speech head, which finds the voices in a soundtrack so the rest can be kept.
    SEPARATOR = "rostrumstudios/bandit-v2"
    SEPARATOR_REVISION = "45ebc82c605dd67b730a357ff0917cf1add6e2a6"
    SEPARATOR_FILES = ("bandit_v2_speech.onnx",)
    SEPARATOR_SIZE_BYTES = 80_780_627
    # Kokoro's ONNX export is published as GitHub release assets: (name, size, sha256).
    KOKORO_RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1"
    KOKORO_FILES: tuple[tuple[str, int, str], ...] = (
        ("kokoro-v1.0.onnx", 325_505_369, "beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a"),
        ("voices-v1.0.bin", 28_214_398, "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"),
    )


class ComputeDefaults:
    """CTranslate2 device and compute type defaults.

    "auto" picks an NVIDIA GPU when CUDA is usable and falls back to the CPU otherwise; the
    "auto" compute type resolves to the GPU's fastest type (float32 on older GPUs, which are
    timed against the CPU first) and int8 on a CPU.
    """

    DEVICE_AUTO = "auto"
    COMPUTE_AUTO = "auto"
    DEFAULT_DEVICE = DEVICE_AUTO
    DEFAULT_COMPUTE_TYPE = COMPUTE_AUTO
    SUPPORTED_DEVICES = [DEVICE_AUTO, "cpu", "cuda"]
    SUPPORTED_COMPUTE_TYPES = [COMPUTE_AUTO, "int8", "float16", "float32"]
    DEVICES: list[tuple[str, str]] = [
        ("Automatic (GPU when available)", DEVICE_AUTO),
        ("CPU", "cpu"),
        ("NVIDIA GPU (CUDA)", "cuda"),
    ]


class TranscriptionDefaults:
    """faster-whisper transcription defaults."""

    DEFAULT_LANGUAGE: str | None = None
    WORD_TIMESTAMPS = True
    BEAM_SIZE = 5
    VAD_FILTER = True
    VAD_MIN_SILENCE_MS = 500
    # Conditioning each window on the previous one lets a single misheard phrase repeat for
    # minutes on long files; turning it off trades a little stylistic consistency for robustness.
    CONDITION_ON_PREVIOUS_TEXT = False
    # Skips silent stretches longer than this when a window looks hallucinated (needs word timestamps).
    HALLUCINATION_SILENCE_S = 2.0
    # Language detection votes over this many 30 s windows, so a music or silent intro can't
    # decide the language for the whole file on its own.
    LANGUAGE_DETECTION_SEGMENTS = 3


class TranslationDefaults:
    """Translation defaults (the models themselves are listed in translation_models.py)."""

    DEFAULT_SOURCE_LANG = "auto"
    DEFAULT_TARGET_LANG = "en"
    DEFAULT_ENGINE = AUTO


class OutputDefaults:
    """Subtitle output format and cue layout defaults."""

    FORMAT_SRT = True
    FORMAT_VTT = False
    FORMAT_LRC = False
    FORMAT_ASS = False
    FORMAT_SBV = False
    # Every subtitle format the app writes, in the order the app lists them.
    FORMATS = ("srt", "vtt", "lrc", "ass", "sbv")
    # Written when a request names no format at all.
    DEFAULT_FORMAT = "srt"
    # Empty means "next to each input file".
    DIRECTORY = ""
    MAX_LINE_LENGTH = 42
    MAX_LINE_LENGTH_RANGE = (20, 80)
    MAX_LINES = 2
    MAX_LINES_RANGE = (1, 3)
    MIN_DURATION_MS = 500
    # A cue is closed early once it runs this long, even when it still has room for more text.
    MAX_CUE_DURATION_S = 7.0
    # A pause between two words at least this long starts a new cue.
    CUE_PAUSE_SPLIT_S = 0.8
    # Scripts written without spaces between words get a shorter line limit (Netflix guidance).
    NO_SPACE_LANGUAGES = frozenset({"zh", "ja", "th", "my", "lo", "km"})
    NO_SPACE_MAX_LINE_LENGTH = 16


class AudioDefaults:
    """Audio decoding defaults (Whisper models expect 16 kHz mono)."""

    SAMPLE_RATE = 16000


class LoggingDefaults:
    """Logging preferences: "critical" keeps errors only, "all" records everything."""

    ENABLE_LOGS = True
    DEFAULT_LOG_LEVEL = "critical"
    SUPPORTED_LOG_LEVELS = ["critical", "all"]
    LOG_FILE_NAME = "ccgen.log"
    MAX_LOG_BYTES = 1_000_000
    LOG_BACKUP_COUNT = 3


class LanguageOptions:
    """Language lists for transcription and translation UI dropdowns."""

    TRANSCRIPTION: list[tuple[str, str | None]] = [
        ("Auto-detect", None),
        ("Arabic", "ar"),
        ("Chinese", "zh"),
        ("English", "en"),
        ("French", "fr"),
        ("German", "de"),
        ("Hindi", "hi"),
        ("Japanese", "ja"),
        ("Korean", "ko"),
        ("Portuguese", "pt"),
        ("Russian", "ru"),
        ("Spanish", "es"),
        ("Turkish", "tr"),
        ("Urdu", "ur"),
    ]

    TRANSLATION_TARGETS: list[tuple[str, str]] = [
        ("Arabic", "ar"),
        ("Chinese", "zh"),
        ("English", "en"),
        ("French", "fr"),
        ("German", "de"),
        ("Hindi", "hi"),
        ("Japanese", "ja"),
        ("Korean", "ko"),
        ("Portuguese", "pt"),
        ("Russian", "ru"),
        ("Spanish", "es"),
        ("Turkish", "tr"),
        ("Urdu", "ur"),
    ]


class TransliterationDefaults:
    """Transliteration scheme and engine defaults."""

    ROMAN = "roman"
    # Media and "auto" sources use the script of the text's language (capabilities.script_for_language).
    SOURCE_AUTO = "auto"
    DEFAULT_SOURCE = ROMAN
    DEFAULT_TARGET = "ur"

    ENGINE_RULE = "rule"
    ENGINE_NEURAL = "neural"
    DEFAULT_ENGINE = AUTO

    ENGINES: list[tuple[str, str]] = [
        ("Automatic (recommended)", AUTO),
        ("Rule-based (fast, offline)", ENGINE_RULE),
        ("Neural (slower, with a download)", ENGINE_NEURAL),
    ]

    SCHEMES: list[tuple[str, str]] = [
        ("Roman / Latin",      "roman"),
        ("Urdu (Nastaliq)",    "ur"),
        ("Hindi (Devanagari)", "hi"),
        ("Bengali",            "bn"),
        ("Gujarati",           "gu"),
        ("Punjabi (Gurmukhi)", "pa"),
        ("Tamil",              "ta"),
        ("Telugu",             "te"),
        ("Kannada",            "kn"),
        ("Malayalam",          "ml"),
        ("Odia",               "or"),
        ("Sinhala",            "si"),
        ("Thai",               "th"),
        ("Burmese",            "my"),
    ]


class DubbingDefaults:
    """Speech synthesis defaults for dubbing."""

    MODE_OMNIVOICE = "omnivoice"
    MODE_ZONOS = "zonos"
    MODE_XTTS = "xtts"
    MODE_KOKORO = "kokoro"
    MODE_PIPER = "piper"
    DEFAULT_MODE = AUTO
    # (label, code, trade-offs shown under the mode picker)
    MODES: list[tuple[str, str, str]] = [
        ("Automatic (recommended)", AUTO,
         "Clones each speaker's voice."),
        ("Voice cloning (OmniVoice)", MODE_OMNIVOICE,
         "Clones each speaker in every language. Best with an NVIDIA GPU. 3.7 GB, for "
         "non-commercial use only."),
        ("Voice cloning for any use (ZONOS3-Mini)", MODE_ZONOS,
         "Clones each speaker, for commercial work too. Arabic, Hindi, Urdu, Chinese, Japanese, and Korean "
         "need a voice recorded in that language. Light on the processor. 2 GB."),
        ("Voice cloning (XTTS-v2)", MODE_XTTS,
         "Clones each speaker, except in Urdu. Slow without a GPU. 1.9 GB, for non-commercial use "
         "only."),
        ("Natural voices (Kokoro)", MODE_KOKORO,
         "Ready-made voices, fast on any PC. English, Spanish, French, Hindi, and Portuguese. "
         "350 MB."),
        ("Light voices (Piper)", MODE_PIPER,
         "Small, fast voices that sound more synthetic. No Japanese or Chinese. About 60 MB each."),
    ]
    VOICE_AUTO = "auto"
    # The best stock voice for the language, a different one for each speaker.
    VOICE_STOCK = "stock"
    # Clone each speaker of the original, whatever engine the other voices use.
    VOICE_ORIGINAL = "original"
    # A voice the user saved: "library:<id>" (see ccgen/core/voice_library.py).
    VOICE_LIBRARY_PREFIX = "library:"
    LANGUAGE_AUTO = "auto"
    SPEAKERS_AUTO = "auto"
    SPEAKERS_SINGLE = "single"
    DEFAULT_SPEAKERS = SPEAKERS_AUTO
    SPEAKERS: list[tuple[str, str]] = [
        ("Detect each speaker", SPEAKERS_AUTO),
        ("One voice for everyone", SPEAKERS_SINGLE),
    ]
    MAX_SPEAKERS = 6
    # Speech may be sped up this much to fit a sentence's time before it runs over.
    MAX_SPEEDUP = 1.35
    MAX_SPEEDUP_RANGE = (1.0, 2.0)
    OUTPUT_REPLACE = "replace"
    OUTPUT_TRACK = "track"
    OUTPUT_WAV = "wav"
    DEFAULT_OUTPUT = OUTPUT_REPLACE
    OUTPUTS: list[tuple[str, str]] = [
        ("Replace the original audio", OUTPUT_REPLACE),
        ("Add as a second audio track", OUTPUT_TRACK),
        ("Audio only (WAV)", OUTPUT_WAV),
    ]
    # What happens to the music and effects behind the original voices.
    BACKGROUND_KEEP = "keep"
    BACKGROUND_QUIETER = "quieter"
    BACKGROUND_REMOVE = "remove"
    DEFAULT_BACKGROUND = BACKGROUND_KEEP
    BACKGROUNDS: list[tuple[str, str]] = [
        ("Keep", BACKGROUND_KEEP),
        ("Quieter", BACKGROUND_QUIETER),
        ("Remove", BACKGROUND_REMOVE),
    ]
    DEFAULT_TRACK = False
    # Cloned speech carries an inaudible mark that says a computer made it.
    WATERMARK = True
    DEVICE_AUTO = "auto"
    DEVICE_CPU = "cpu"
    DEVICES: list[tuple[str, str]] = [
        ("Automatic (best device)", DEVICE_AUTO),
        ("CPU", DEVICE_CPU),
    ]
    # How carefully OmniVoice refines its speech; "auto" follows the performance profile.
    QUALITY_FULL = "full"
    QUALITY_FAST = "fast"
    DEFAULT_QUALITY = AUTO
    # (label, code, trade-offs shown under the picker)
    QUALITIES: list[tuple[str, str, str]] = [
        ("Automatic", AUTO, "Follows the performance profile."),
        ("Full quality", QUALITY_FULL, "Best with a GPU."),
        ("Fast mode", QUALITY_FAST,
         "As clear, in a quarter of the time."),
    ]
    # Sample rate of the assembled dub track.
    TRACK_RATE = 48000
    # Languages offered for dubbing: every spoken language the app transcribes.
    LANGUAGES: list[tuple[str, str]] = [(label, code) for label, code in LanguageOptions.TRANSCRIPTION if code]


def get_default_settings() -> dict[str, Any]:
    """Return the complete default settings dictionary."""
    return {
        "version": SETTINGS_VERSION,
        "model": {
            "name": ModelDefaults.DEFAULT_MODEL,
            "device": ComputeDefaults.DEFAULT_DEVICE,
            "compute_type": ComputeDefaults.DEFAULT_COMPUTE_TYPE,
        },
        "transcription": {
            "language": TranscriptionDefaults.DEFAULT_LANGUAGE,
            "word_timestamps": TranscriptionDefaults.WORD_TIMESTAMPS,
            "beam_size": TranscriptionDefaults.BEAM_SIZE,
            "vad_filter": TranscriptionDefaults.VAD_FILTER,
        },
        "translation": {
            "source_lang": TranslationDefaults.DEFAULT_SOURCE_LANG,
            "target_lang": TranslationDefaults.DEFAULT_TARGET_LANG,
            "engine": TranslationDefaults.DEFAULT_ENGINE,
            "nllb_terms_accepted": False,
        },
        "output": {
            "directory": OutputDefaults.DIRECTORY,
            "srt": OutputDefaults.FORMAT_SRT,
            "vtt": OutputDefaults.FORMAT_VTT,
            "lrc": OutputDefaults.FORMAT_LRC,
            "ass": OutputDefaults.FORMAT_ASS,
            "sbv": OutputDefaults.FORMAT_SBV,
            "max_line_length": OutputDefaults.MAX_LINE_LENGTH,
            "max_lines": OutputDefaults.MAX_LINES,
        },
        "logging": {
            "enable_logs": LoggingDefaults.ENABLE_LOGS,
            "log_level": LoggingDefaults.DEFAULT_LOG_LEVEL,
        },
        "transliteration": {
            "source": TransliterationDefaults.DEFAULT_SOURCE,
            "target": TransliterationDefaults.DEFAULT_TARGET,
            "engine": TransliterationDefaults.DEFAULT_ENGINE,
        },
        "dubbing": {
            "mode": DubbingDefaults.DEFAULT_MODE,
            "speakers": DubbingDefaults.DEFAULT_SPEAKERS,
            "max_speedup": DubbingDefaults.MAX_SPEEDUP,
            "output": DubbingDefaults.DEFAULT_OUTPUT,
            "background": DubbingDefaults.DEFAULT_BACKGROUND,
            "default_track": DubbingDefaults.DEFAULT_TRACK,
            "watermark": DubbingDefaults.WATERMARK,
            "device": DubbingDefaults.DEVICE_AUTO,
            "quality": DubbingDefaults.DEFAULT_QUALITY,
            "xtts_terms_accepted": False,
            "omnivoice_terms_accepted": False,
        },
        "performance": {
            "profile": ProfileDefaults.DEFAULT_PROFILE,
            # The profile recommended for this PC, the hardware it was based on, and a
            # fingerprint that tells when the hardware changed.
            "recommended": "",
            "hardware": "",
            "hardware_id": "",
            "keep_responsive": ProfileDefaults.KEEP_RESPONSIVE,
        },
        "ui": {
            "theme": "system",
        },
        "updates": {
            "auto_check": UpdateDefaults.AUTO_CHECK,
            "auto_install": UpdateDefaults.AUTO_INSTALL,
            "allow_metered": UpdateDefaults.ALLOW_METERED,
        },
    }
