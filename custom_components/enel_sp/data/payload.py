"""Payload do coordinator: a conta do cliente e as suas instalações ativas."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping
    from datetime import datetime

    from .account import EnelSpAccount
    from .installation_data import EnelSpInstallationData


@dataclass(frozen=True)
class EnelSpPayload:
    """
    Dados da conta do cliente e de cada instalação, indexados pelo número.

    ``fetched_at`` é o instante em que o portal entregou estes dados; fica None num
    payload restaurado de um arquivo salvo antes de o campo existir.
    """

    account: EnelSpAccount
    installations: Mapping[str, EnelSpInstallationData]
    fetched_at: datetime | None = None
