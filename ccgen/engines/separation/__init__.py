# separation - split a soundtrack into the voices and everything behind them

from ccgen.engines.separation.base import RATE, Separator
from ccgen.engines.separation.bandit_engine import MODEL_ID, BanditSeparator


def create_separator(device: str) -> Separator:
    """The engine that takes voices out of a soundtrack, not loaded yet."""
    return BanditSeparator(device)


__all__ = ["MODEL_ID", "RATE", "Separator", "create_separator"]
