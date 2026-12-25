"""Leitura dos valores nos formatos que a ANEEL publica."""

from datetime import date
from typing import TYPE_CHECKING

from ...api.parsers import read_text

if TYPE_CHECKING:
    from ...models import JsonValue

_KILO = 1000


def read_rate(value: JsonValue) -> float | None:
    """Lê um valor em BRL/MWh (``1.234,56``, ``,00``) e o retorna em BRL/kWh."""
    try:
        return float(read_text(value).replace(".", "").replace(",", ".")) / _KILO
    except ValueError:
        return None


def read_date(value: JsonValue) -> date | None:
    """Lê uma data em ISO 8601, ou None quando ela falta ou não existe."""
    try:
        return date.fromisoformat(read_text(value))
    except ValueError:
        return None
