"""O que o cliente lê de um JWT da Enel."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class EnelSpTokenClaims:
    """De quem é o token e quando ele expira, em segundos desde a época Unix."""

    subject: str | None
    expires_at: float | None
