"""Parser do envelope das respostas da API CKAN."""

from collections.abc import Mapping
from typing import TYPE_CHECKING

from ...api import EnelSpApiClientError
from ...api.parsers import parse_json_object

if TYPE_CHECKING:
    from ...models import JsonValue


def parse_records(text: str, what: str) -> JsonValue:
    """Retorna os registros da página que o ``datastore_search`` devolveu."""
    answer = parse_json_object(text, what)
    result = answer.get("result")
    if answer.get("success") is not True or not isinstance(result, Mapping):
        msg = f"Failed to fetch {what}: the search was not successful"
        raise EnelSpApiClientError(msg)
    return result.get("records")
