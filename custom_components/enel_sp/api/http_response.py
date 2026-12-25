"""O que o cliente da API guarda de uma troca HTTP."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from yarl import URL


@dataclass(frozen=True, slots=True)
class EnelSpHttpResponse:
    """Status, destino do redirecionamento (vazio quando não há) e corpo."""

    status: int
    location: URL
    text: str
