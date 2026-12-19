"""Formato tipado do token que autoriza os serviços apoiados no SAP."""

from __future__ import annotations

from typing import TypedDict


class EnelSpServicesToken(TypedDict, total=False):
    """Resposta de ``exp-autenticar-aux-pro/api/token``."""

    access_token: str
