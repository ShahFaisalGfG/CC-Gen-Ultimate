# model_cache.py - keeps recently loaded models in memory between jobs
#
# Loading a Whisper or neural transliteration model takes seconds to minutes and up to several
# GB of RAM, and every file in a queue runs as its own job. Engines look their model up here
# first, so a queue of files loads each model once. Each cache holds a single entry by default:
# switching models lets go of the previous one before the next is loaded, so the two are never in
# memory together. When a model doesn't fit, the other engines' models make room for it.

import gc
import logging
import threading
from collections import OrderedDict
from typing import Callable, Generic, Hashable, TypeVar

from ccgen.core.errors import is_memory_error

_log = logging.getLogger(__name__)

_T = TypeVar("_T")

_registry: list["ModelCache"] = []
_registry_lock = threading.Lock()


class ModelCache(Generic[_T]):
    """Thread-safe least-recently-used cache of loaded models for one engine family."""

    def __init__(self, name: str, capacity: int = 1) -> None:
        self._name = name
        self._capacity = max(1, capacity)
        self._items: "OrderedDict[Hashable, _T]" = OrderedDict()
        self._lock = threading.Lock()
        with _registry_lock:
            _registry.append(self)

    def get_or_load(self, key: Hashable, loader: Callable[[], _T]) -> _T:
        """Return the cached model for `key`, calling `loader` to create it on a miss.

        The loader runs under the cache lock, so two jobs asking for the same model never
        download or load it twice in parallel.
        """
        with self._lock:
            if key in self._items:
                self._items.move_to_end(key)
                _log.debug("%s cache hit: %s", self._name, key)
                return self._items[key]
            while len(self._items) >= self._capacity:
                evicted = self._items.popitem(last=False)[0]
                _log.info("%s cache evicted %s", self._name, evicted)
            value = with_room(loader)
            self._items[key] = value
            return value

    def clear(self, wait: bool = True) -> int:
        """Drop every cached model so its memory can be reclaimed, and return how many there were.

        Without `wait`, a cache that is loading a model right now is left alone.
        """
        if not self._lock.acquire(blocking=wait):
            return 0
        try:
            count = len(self._items)
            if count:
                _log.info("%s cache released %d model(s)", self._name, count)
            self._items.clear()
            return count
        finally:
            self._lock.release()


def release_all(wait: bool = True) -> int:
    """Clear every model cache, e.g. once a processing queue has finished; return how many models
    were in them. Without `wait`, a cache that is loading a model is left alone."""
    with _registry_lock:
        caches = list(_registry)
    return sum(cache.clear(wait) for cache in caches)


def with_room(load: Callable[[], _T]) -> _T:
    """Call `load`, and when there is too little memory, let go of the other engines' models and
    try once more. They are only kept to save time, and load again when they are next needed."""
    try:
        return load()
    except Exception as error:
        if not is_memory_error(error) or not release_all(wait=False):
            raise
        _log.warning("Too little memory; the other models were released to make room: %r", error)
    gc.collect()
    return load()
