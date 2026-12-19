"""Formato tipado dos tokens que o login do usuário entrega."""

from __future__ import annotations

from typing import TypedDict


class EnelSpUserTokens(TypedDict, total=False):
    """Resposta de ``tokenUid/Get`` e de ``refreshTokenUid/Get``."""

    id_token: str
    refresh_token: str
