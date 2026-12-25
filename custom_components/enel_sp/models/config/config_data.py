"""Formato tipado das credenciais persistidas na config entry."""

from typing import TypedDict


class EnelSpConfigData(TypedDict):
    """Formato das credenciais persistidas na config entry."""

    username: str
    password: str
