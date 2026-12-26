"""Tudo o que o coordinator guarda para uma instalação."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..bill import EnelSpBillStatus

if TYPE_CHECKING:
    from datetime import datetime

    from ..bill import EnelSpBill, EnelSpBillComposition
    from .installation import EnelSpInstallation


@dataclass(frozen=True, slots=True)
class EnelSpInstallationData:
    """
    Uma instalação com as suas contas, da mais antiga à mais nova.

    ``fetched_at`` só existe quando as contas são mais antigas que o payload, porque a
    última consulta desta instalação falhou.
    """

    installation: EnelSpInstallation
    bills: tuple[EnelSpBill, ...]
    compositions: tuple[EnelSpBillComposition, ...] = ()
    fetched_at: datetime | None = None

    @property
    def latest_bill(self) -> EnelSpBill | None:
        """Retorna a conta mais recente que o portal publicou, se houver."""
        return self.bills[-1] if self.bills else None

    @property
    def open_bills(self) -> tuple[EnelSpBill, ...]:
        """Retorna as contas que ainda aguardam pagamento, incluindo as vencidas."""
        return tuple(
            bill for bill in self.bills if bill.status is not EnelSpBillStatus.PAID
        )

    @property
    def open_amount(self) -> float | None:
        """Retorna o total das contas em aberto, ou None se falta o valor de alguma."""
        amounts = [bill.amount for bill in self.open_bills]
        known = [amount for amount in amounts if amount is not None]
        return round(sum(known), 2) if len(known) == len(amounts) else None
