"""Parser do envelope dos serviços apoiados no SAP."""

from collections.abc import Mapping
from typing import TYPE_CHECKING

from ..exceptions import EnelSpApiClientError
from .json_values import parse_json_object, read_text

if TYPE_CHECKING:
    from ...models import JsonObject


def parse_service_body(text: str, what: str, *, is_required: bool = True) -> JsonObject:
    """
    Retorna o ``Body``, levantando um erro quando o serviço recusou o pedido.

    A falta dele também é um erro, para não passar por uma resposta vazia, a menos que
    quem chama não vá lê-lo (``is_required=False``).
    """
    body = parse_json_object(text, what).get("Body")
    if not isinstance(body, Mapping):
        if not is_required:
            return {}
        msg = f"Failed to fetch {what}: the answer has no body"
        raise EnelSpApiClientError(msg)
    if body.get("E_RESULT"):
        reason = read_text(body.get("E_MSG")) or read_text(
            body.get("DescripcionResultado")
        )
        msg = f"Failed to fetch {what}: {reason or 'the service gave no reason'}"
        raise EnelSpApiClientError(msg)
    return body
