"""Revisão de uma série guardada com o que as contas dizem agora."""

from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.util import dt as dt_util

from .billed_month import EnelSpBilledMonth
from .series_row import EnelSpSeriesRow

if TYPE_CHECKING:
    from collections.abc import Iterable
    from datetime import datetime


type _Month = tuple[int, int]


def revise_series(
    stored: Iterable[EnelSpSeriesRow],
    billed: Iterable[EnelSpBilledMonth],
    previously_billed: Iterable[EnelSpBilledMonth],
    *,
    digits: int,
) -> list[EnelSpSeriesRow]:
    """
    Retorna as linhas a gravar: as novas e as que mudam de estado ou de soma.

    Um mês guardado mantém o que acrescenta à soma, inclusive um ajuste que o usuário
    fez à mão, até a conta dele mudar. Como a soma é acumulada, um mês corrigido ou
    publicado com atraso muda também todas as linhas depois dele.
    """
    stored_by_month = {_month_of(row.start): row for row in stored}
    billed_by_month = _by_month(billed)
    previous_by_month = _by_month(previously_billed)
    revised: list[EnelSpSeriesRow] = []
    total = 0.0
    previous_total = 0.0
    for key in sorted(stored_by_month.keys() | billed_by_month.keys()):
        row = stored_by_month.get(key)
        month = billed_by_month.get(key)
        if month is not None and (
            row is None or _has_changed(month, row, previous_by_month.get(key))
        ):
            total += month.value
        elif row is not None:
            total += row.total - previous_total
        if row is not None:
            previous_total = row.total
        updated = _updated_row(row, month, round(total, digits))
        if updated != row:
            revised.append(updated)
    return revised


def _has_changed(
    month: EnelSpBilledMonth,
    row: EnelSpSeriesRow,
    previous: EnelSpBilledMonth | None,
) -> bool:
    """
    Indica se a conta do mês mudou desde que a linha foi gravada.

    O estado guardado é o que a conta dizia. Na série de energia ele é a leitura, e
    não o consumo, então um consumo corrigido com a mesma leitura só aparece na
    comparação com a consulta anterior.
    """
    return (month.state is not None and month.state != row.state) or (
        previous is not None and month.value != previous.value
    )


def _by_month(billed: Iterable[EnelSpBilledMonth]) -> dict[_Month, EnelSpBilledMonth]:
    by_month: dict[_Month, EnelSpBilledMonth] = {}
    for month in billed:
        key = _month_of(month.start)
        earlier = by_month.get(key)
        by_month[key] = month if earlier is None else _joined(earlier, month)
    return by_month


def _joined(earlier: EnelSpBilledMonth, later: EnelSpBilledMonth) -> EnelSpBilledMonth:
    """Junta duas contas do mesmo mês, que somam no total dele."""
    return EnelSpBilledMonth(
        start=earlier.start,
        value=earlier.value + later.value,
        state=earlier.state if later.state is None else later.state,
    )


def _updated_row(
    row: EnelSpSeriesRow | None, month: EnelSpBilledMonth | None, total: float
) -> EnelSpSeriesRow:
    """Junta a linha guardada, se houver, ao que a conta do mês informa."""
    sources = [source for source in (month, row) if source is not None]
    return EnelSpSeriesRow(
        start=sources[-1].start,
        state=next(
            (source.state for source in sources if source.state is not None), None
        ),
        total=total,
    )


def _month_of(start: datetime) -> _Month:
    """
    Retorna o ano e o mês de uma linha, seja qual for o fuso em que foi gravada.

    A meia-noite local que inicia um mês fica a menos de um dia do começo dele em UTC.
    Sem isso, uma mudança de fuso no Home Assistant duplicaria os meses guardados.
    """
    day_after = dt_util.as_utc(start) + timedelta(days=1)
    return day_after.year, day_after.month
