"""O que o cliente da API guarda de uma troca HTTP."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EnelSpHttpResponse:
    """Status, destino do redirecionamento (vazio quando não há) e corpo."""

    status: int
    location: str
    text: str
