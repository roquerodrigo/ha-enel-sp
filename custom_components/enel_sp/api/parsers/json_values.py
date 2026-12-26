"""Leitura de valores de um payload cujos tipos a origem não garante."""

import json
import math
from collections.abc import Mapping
from typing import TYPE_CHECKING

from ...const import LOGGER
from ..exceptions import EnelSpApiClientError

if TYPE_CHECKING:
    from ...models import JsonObject, JsonValue


def parse_json(text: str, what: str) -> JsonValue:
    """Interpreta um documento JSON, nomeando no erro o que não era um."""
    try:
        parsed: JsonValue = json.loads(text)
    except ValueError:
        msg = f"Failed to parse {what}: the answer is not JSON"
        raise EnelSpApiClientError(msg) from None
    return parsed


def parse_json_object(text: str, what: str) -> JsonObject:
    """Interpreta um objeto JSON, nomeando no erro o que não era um."""
    parsed = parse_json(text, what)
    if not isinstance(parsed, Mapping):
        msg = f"Failed to parse {what}: unexpected shape"
        raise EnelSpApiClientError(msg)
    return parsed


def read_text(value: JsonValue) -> str:
    """Retorna o texto sem espaços em volta, vazio quando ele falta."""
    return value.strip() if isinstance(value, str) else ""


def read_number(value: JsonValue, digits: int | None = None) -> float | None:
    """
    Lê um número que pode vir como texto, arredondado quando ``digits`` é dado.

    Retorna None quando ele falta ou não é um número. Um 0 no lugar entraria nas
    estatísticas como se fosse uma leitura.
    """
    if value is None or value == "":
        return None
    try:
        number = float(value) if isinstance(value, str | int | float) else math.nan
    except ValueError:
        number = math.nan
    if isinstance(value, bool) or not math.isfinite(number):
        LOGGER.debug("Ignored a field that is not a number")
        return None
    return number if digits is None else round(number, digits)


def read_charge(value: JsonValue, digits: int | None = None) -> float | None:
    """
    Lê uma parcela da conta, em que um campo em branco significa que não foi cobrada.

    Vale para os tributos e a composição, que não são contadores: sem isso, uma conta
    isenta de ICMS deixaria o preço da energia sem valor.
    """
    if value is None or (isinstance(value, str) and not value.strip()):
        return 0.0
    return read_number(value, digits)
