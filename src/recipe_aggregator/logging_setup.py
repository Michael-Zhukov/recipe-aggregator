"""Налаштування журналювання застосунку."""

import logging
import sys

from .errors import ConfigError


def setup(level: str = "INFO") -> None:
    """Налаштовує журналювання один раз, у точці входу."""
    normalized_level = level.upper()

    if normalized_level not in {"DEBUG", "INFO", "WARNING", "ERROR"}:
        raise ConfigError("invalid log level")

    logging.basicConfig(
        level=normalized_level,
        format="%(asctime)s %(levelname)-8s %(name)s | %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stderr,
    )
