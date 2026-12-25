"""Leitura de valores de um payload cujos tipos a origem não garante."""

import json
from collections.abc import Mapping
from typing import TYPE_CHECKING

from ..exceptions import EnelSpApiClientError

if TYPE_CHECKING:
    from ...models import JsonObject, JsonValue


def parse_json_object(text: str, what: str) -> JsonObject:
    """Interpreta um objeto JSON, nomeando no erro o que não era um."""
    try:
        parsed: JsonValue = json.loads(text)
    except ValueError:
        msg = f"Failed to parse {what}: the answer is not JSON"
        raise EnelSpApiClientError(msg) from None
    if not isinstance(parsed, Mapping):
        msg = f"Failed to parse {what}: unexpected shape"
        raise EnelSpApiClientError(msg)
    return parsed


def read_text(value: JsonValue) -> str:
    """Retorna o texto sem espaços em volta, vazio quando ele falta."""
    return value.strip() if isinstance(value, str) else ""


def read_objects(value: JsonValue) -> list[JsonObject]:
    """Retorna os objetos de uma lista, sem os itens de outro tipo."""
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, Mapping)]


def read_number(value: JsonValue) -> float:
    """Lê um campo numérico que pode vir como texto ou estar ausente."""
    if value in (None, ""):
        return 0.0
    return float(value)  # type: ignore[arg-type]
