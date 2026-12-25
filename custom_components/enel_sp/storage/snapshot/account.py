"""Formato salvo da conta do cliente."""

from typing import TYPE_CHECKING, TypedDict

if TYPE_CHECKING:
    from .installation import EnelSpStoredInstallation


class EnelSpStoredAccount(TypedDict):
    """Conta do cliente como fica em disco."""

    enel_id: str
    name: str
    tariff_flag: str
    installations: list[EnelSpStoredInstallation]
