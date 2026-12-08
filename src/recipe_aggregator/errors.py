"""Ієрархія винятків застосунку."""


class RecipeAggregatorError(Exception):
    """Базовий виняток застосунку."""


class SourceError(RecipeAggregatorError):
    """Помилка джерела даних."""


class ParseError(SourceError):
    """Помилка розбору запису."""


class ConfigError(RecipeAggregatorError):
    """Некоректна конфігурація застосунку."""


class StorageError(RecipeAggregatorError):
    """Помилка підключення, схеми або транзакції бази даних."""
