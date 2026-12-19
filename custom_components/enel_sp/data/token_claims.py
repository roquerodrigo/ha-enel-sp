"""Formato tipado das claims lidas dos JWTs da Enel."""

from __future__ import annotations

from typing import TypedDict


class EnelSpTokenClaims(TypedDict, total=False):
    """Subconjunto das claims do ``id_token`` e do ``enel-jwt-token``."""

    sub: str
    exp: int
