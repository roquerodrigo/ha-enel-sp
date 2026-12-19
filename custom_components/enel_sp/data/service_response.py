"""Envelope tipado compartilhado pelos serviços apoiados no SAP."""

from __future__ import annotations

from typing import TYPE_CHECKING, TypedDict

if TYPE_CHECKING:
    from .composition_row import EnelSpCompositionRow
    from .history_row import EnelSpHistoryRow
    from .installation_row import EnelSpInstallationRow


class EnelSpServiceBody(TypedDict, total=False):
    """Corpo da resposta de um serviço; ``E_RESULT`` vem vazio em caso de sucesso."""

    E_RESULT: str
    E_MSG: str
    DescripcionResultado: str
    E_NOME: str
    E_SOBRENOME: str
    E_BANDEIRA: str
    ET_INST: list[EnelSpInstallationRow] | None
    ET_HISTORICO: list[EnelSpHistoryRow] | None
    ET_COMPOSICAO: list[EnelSpCompositionRow] | None


class EnelSpServiceResponse(TypedDict, total=False):
    """Envelope de toda resposta de serviço no formato ``Header``/``Body``."""

    Body: EnelSpServiceBody
