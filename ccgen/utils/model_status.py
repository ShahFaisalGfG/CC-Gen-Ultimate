# model_status.py - checks whether a model/engine/language asset is already cached locally,
# so the settings UI can show a downloaded vs needs-download indicator without any network call.

import json
import logging
from pathlib import Path
from typing import Any, Optional

from argostranslate import settings as argos_settings
from huggingface_hub import scan_cache_dir
from huggingface_hub.errors import CacheNotFound

from ccgen.config.defaults import ModelRepos

_log = logging.getLogger(__name__)


def scan_hf_cache() -> Optional[Any]:
    """Scan the local Hugging Face cache once; returns None when the scan fails.

    Pass the result to the *_cached() helpers when checking several models in a row, since
    each scan walks the whole cache directory.
    """
    try:
        return scan_cache_dir()
    except CacheNotFound:
        return None  # nothing was downloaded yet
    except Exception:
        _log.debug("Failed to scan Hugging Face cache", exc_info=True)
        return None


def whisper_cached(model_name: str, cache_info: Optional[Any] = None) -> bool:
    """Return True when the given Whisper model is already cached locally."""
    repo_id = ModelRepos.WHISPER.get(model_name)
    if repo_id is None:
        return False
    return _repo_cached(repo_id, cache_info)


def neural_translit_cached(source: str, target: str, cache_info: Optional[Any] = None) -> bool:
    """Return True when the neural transliteration backend for this pair is already cached."""
    pair = (source, target)
    if pair in ModelRepos.M2M100:
        cache_info = cache_info if cache_info is not None else scan_hf_cache()
        return (
            _repo_cached(ModelRepos.M2M100[pair], cache_info)
            and _repo_cached(ModelRepos.M2M100_TOKENIZER, cache_info)
        )
    if source in ("hi", "pa") and target == "ur":
        return _repo_cached(ModelRepos.REKHTA, cache_info)
    return False


def installed_argos_pairs() -> dict[tuple[str, str], Path]:
    """The folder of each installed Argos package, by its (source, target) languages.

    Read from the packages' own metadata.json: Argos' package module brings PyTorch along, which takes
    seconds and gigabytes that a list has no use for. A folder that can't be read is left out.
    """
    pairs: dict[tuple[str, str], Path] = {}
    for root in argos_settings.package_dirs:
        for metadata in sorted(Path(root).glob("*/metadata.json")):
            try:
                described = json.loads(metadata.read_text(encoding="utf-8"))
                pairs.setdefault((described["from_code"], described["to_code"]), metadata.parent)
            except (OSError, ValueError, KeyError, TypeError):
                _log.warning("Skipped an Argos package that can't be read: %s", metadata.parent.name)
    return pairs


def translation_pair_cached(source: str, target: str) -> bool:
    """Return True when an installed Argos package already covers this language pair.

    An empty/unknown `source` (e.g. Auto-detect) falls back to checking any installed
    package that targets `target`, since the real source is only known at run time.
    """
    pairs = installed_argos_pairs()
    return (source, target) in pairs if source else any(to_code == target for _, to_code in pairs)


def _repo_cached(repo_id: str, cache_info: Optional[Any] = None) -> bool:
    """Return True when `repo_id` is fully present in the local Hugging Face cache.

    A repo interrupted mid-download (app crash, force-close) leaves its small metadata
    files resolved but its large weight file as a stray `.incomplete` blob with no
    snapshot symlink - scan_cache_dir() still lists that repo, so completeness also
    requires no leftover `.incomplete` blob anywhere under it.
    """
    try:
        if cache_info is None:
            cache_info = scan_cache_dir()
        for repo in cache_info.repos:
            if repo.repo_id == repo_id:
                return not any(Path(repo.repo_path, "blobs").glob("*.incomplete"))
        return False
    except CacheNotFound:
        return False
    except Exception:
        _log.debug("Failed to scan Hugging Face cache", exc_info=True)
        return False
