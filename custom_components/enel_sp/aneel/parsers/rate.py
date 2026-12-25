"""Leitura dos valores em BRL/MWh que a ANEEL publica."""

from typing import TYPE_CHECKING

from ...api.parsers import read_text

if TYPE_CHECKING:
    from ...models import JsonValue

_KILO = 1000


def read_rate(value: JsonValue) -> float:
    """Lê um valor no formato brasileiro (``1.234,56``, ``,00``) em BRL/kWh."""
    text = read_text(value)
    if not text:
        return 0.0
    return float(text.replace(".", "").replace(",", ".")) / _KILO
