"""Uma conta mensal de energia elétrica de uma instalação."""

from dataclasses import dataclass
from datetime import date

from .status import EnelSpBillStatus

_PAID_MARKERS = ("pag", "compens")
_OVERDUE_MARKERS = ("venc", "atras")
_OPEN_MARKERS = ("abert", "pend", "emit")


@dataclass(frozen=True, slots=True)
class EnelSpBill:
    """
    Conta de um mês de faturamento, com valores em BRL e energia em kWh.

    ``icms_rate`` é a alíquota de ICMS em porcentagem, e ``energy_amount`` é o valor da
    energia consumida sem tributos nem adicional de bandeira. ``processed_on`` é o dia
    em que a Enel atualizou o histórico de onde a conta saiu. Um valor que o portal não
    informou é None, menos nos tributos, em que um campo em branco é um 0.
    """

    year: int
    month: int
    amount: float | None
    consumption: float | None
    days: int | None
    daily_consumption: float | None
    due_date: date | None
    status_text: str
    meter_reading: float | None
    icms: float | None
    icms_rate: float | None
    energy_amount: float | None
    taxes: float | None
    interest: float | None
    processed_on: date | None

    @property
    def period_start(self) -> date:
        """Retorna o primeiro dia do mês de faturamento."""
        return date(self.year, self.month, 1)

    @property
    def status(self) -> EnelSpBillStatus | None:
        """
        Classifica a situação em texto livre do portal.

        O portal retorna rótulos em português como ``Paga``; casar pelos radicais das
        palavras mantém o mapeamento tolerante a variantes como ``Em aberto`` ou
        ``Vencida``, enquanto qualquer texto desconhecido dá None. Uma conta
        ``Em Compensação`` já foi paga e só aguarda a compensação bancária, então
        conta como paga.
        """
        text = self.status_text.casefold()
        if any(marker in text for marker in _PAID_MARKERS):
            return EnelSpBillStatus.PAID

        if any(marker in text for marker in _OVERDUE_MARKERS):
            return EnelSpBillStatus.OVERDUE

        if any(marker in text for marker in _OPEN_MARKERS):
            return EnelSpBillStatus.OPEN

        return None
