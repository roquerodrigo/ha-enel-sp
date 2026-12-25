"""Formato salvo do arquivo salvo."""

from typing import TYPE_CHECKING, NotRequired, TypedDict

if TYPE_CHECKING:
    from .account import EnelSpStoredAccount
    from .installation_data import EnelSpStoredInstallationData


class EnelSpStoredPayload(TypedDict):
    """Tudo o que o arquivo guarda."""

    account: EnelSpStoredAccount
    installations: list[EnelSpStoredInstallationData]
    fetched_at: NotRequired[str | None]
