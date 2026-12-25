"""Leitura de uma lista de linhas em que algumas podem ser inúteis."""

from collections.abc import Mapping
from typing import TYPE_CHECKING

from ...const import LOGGER
from ..exceptions import EnelSpApiClientError

if TYPE_CHECKING:
    from collections.abc import Callable

    from ...models import JsonObject, JsonValue


def parse_rows[T](
    rows: JsonValue,
    parse_row: Callable[[JsonObject], T | None],
    *,
    key: str,
    what: str,
) -> list[T]:
    """
    Monta um item por linha, pulando as que ``parse_row`` recusa com None.

    Uma linha sem ``key`` é um preenchimento da origem, e a falta da lista significa
    que não há nada. Já uma lista em que nada se aproveita é um formato desconhecido:
    ela levanta um erro, em vez de passar por uma lista vazia.
    """
    if rows is None:
        return []
    if not isinstance(rows, list):
        msg = f"Failed to parse {what}: unexpected shape"
        raise EnelSpApiClientError(msg)
    items: list[T] = []
    unreadable = 0
    for row in rows:
        if isinstance(row, Mapping) and row.get(key) in (None, ""):
            continue
        item = parse_row(row) if isinstance(row, Mapping) else None
        if item is None:
            unreadable += 1
        else:
            items.append(item)
    if unreadable:
        LOGGER.debug("Skipped %d unreadable rows of %s", unreadable, what)
        if not items:
            msg = f"Failed to parse {what}: no row is readable"
            raise EnelSpApiClientError(msg)
    return items
