"""Formato do arquivo com os tokens da sessão."""

from typing import TypedDict


class EnelSpStoredTokens(TypedDict):
    """Tokens da sessão como ficam em disco."""

    enel_id: str
    refresh_token: str | None
    services_token: str | None
    services_token_expires_at: float
