"""Formato salvo de uma instalação com as suas contas."""

from typing import TYPE_CHECKING, TypedDict

if TYPE_CHECKING:
    from .bill import EnelSpStoredBill
    from .bill_composition import EnelSpStoredBillComposition
    from .installation import EnelSpStoredInstallation


class EnelSpStoredInstallationData(TypedDict):
    """Instalação e as suas contas como ficam em disco."""

    installation: EnelSpStoredInstallation
    bills: list[EnelSpStoredBill]
    compositions: list[EnelSpStoredBillComposition]
