# test_model_cache.py - unit tests for ccgen.engines.model_cache

import weakref
from unittest.mock import MagicMock

import pytest

from ccgen.engines.model_cache import ModelCache, release_all


class TestModelCache:
    def test_loader_runs_once_per_key(self):
        cache = ModelCache("test")
        loader = MagicMock(return_value="model")
        assert cache.get_or_load("a", loader) == "model"
        assert cache.get_or_load("a", loader) == "model"
        loader.assert_called_once()

    def test_capacity_one_evicts_previous_model(self):
        cache = ModelCache("test")
        cache.get_or_load("a", lambda: "A")
        cache.get_or_load("b", lambda: "B")
        loader = MagicMock(return_value="A2")
        assert cache.get_or_load("a", loader) == "A2"
        loader.assert_called_once()

    def test_the_previous_model_is_gone_before_the_next_one_loads(self):
        class Model:
            pass

        cache = ModelCache("test")
        previous = weakref.ref(cache.get_or_load("a", Model))
        alive = []
        cache.get_or_load("b", lambda: alive.append(previous() is not None))
        assert alive == [False]

    def test_release_all_clears_every_cache(self):
        cache = ModelCache("test")
        cache.get_or_load("a", lambda: "A")
        release_all()
        loader = MagicMock(return_value="A")
        cache.get_or_load("a", loader)
        loader.assert_called_once()

    def test_other_models_make_room_for_one_that_does_not_fit(self):
        other, cache = ModelCache("other"), ModelCache("test")
        other.get_or_load("a", lambda: "A")
        loader = MagicMock(side_effect=[MemoryError(), "model"])
        assert cache.get_or_load("b", loader) == "model"
        reload = MagicMock(return_value="A")
        other.get_or_load("a", reload)
        reload.assert_called_once()

    def test_too_little_memory_is_reported_when_nothing_can_make_room(self):
        loader = MagicMock(side_effect=MemoryError())
        with pytest.raises(MemoryError):
            ModelCache("test").get_or_load("a", loader)
        loader.assert_called_once()

    def test_failed_load_is_not_cached(self):
        cache = ModelCache("test")
        failing = MagicMock(side_effect=RuntimeError("boom"))
        try:
            cache.get_or_load("a", failing)
        except RuntimeError:
            pass
        assert cache.get_or_load("a", lambda: "ok") == "ok"
