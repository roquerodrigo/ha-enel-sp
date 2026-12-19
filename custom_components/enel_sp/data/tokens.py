"""Tokens que mantêm a sessão do cliente com a Enel."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EnelSpTokens:
    """
    Estado da sessão que sobrevive a reinícios do Home Assistant.

    ``services_token_expires_at`` já desconta a margem de renovação, em segundos
    desde a época Unix; ``enel_id`` acompanha o ``enel-jwt-token`` porque, sem o
    ``id_token`` que o originou, é a única forma de saber de quem ele é.
    """

    enel_id: str = ""
    refresh_token: str | None = None
    services_token: str | None = None
    services_token_expires_at: float = 0.0
