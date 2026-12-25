"""Revisão de uma série guardada com o que as contas dizem agora."""

from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.util import dt as dt_util

from .billed_month import EnelSpBilledMonth
from .series_row import EnelSpSeriesRow

if TYPE_CHECKING:
    from collections.abc import Iterable
    from datetime import datetime


def revise_series(
    stored: Iterable[EnelSpSeriesRow],
    billed: Iterable[EnelSpBilledMonth],
    *,
    digits: int,
) -> list[EnelSpSeriesRow]:
    """
    Retorna as linhas a gravar: as novas e as que mudam de estado ou de soma.

    O que as contas informam vence o que está guardado, e um mês que elas não informam
    mantém o que já acrescentava à soma. Como a soma é acumulada, um mês corrigido ou
    publicado com atraso muda também todas as linhas depois dele.
    """
    stored_by_month = {_month_of(row.start): row for row in stored}
    billed_by_month: dict[tuple[int, int], EnelSpBilledMonth] = {}
    for month in billed:
        key = _month_of(month.start)
        earlier = billed_by_month.get(key)
        billed_by_month[key] = month if earlier is None else _joined(earlier, month)
    revised: list[EnelSpSeriesRow] = []
    total = 0.0
    previous_total = 0.0
    for key in sorted(stored_by_month.keys() | billed_by_month.keys()):
        row = stored_by_month.get(key)
        billed_month = billed_by_month.get(key)
        if billed_month is not None:
            total += billed_month.value
        elif row is not None:
            total += row.total - previous_total
        if row is not None:
            previous_total = row.total
        updated = _updated_row(row, billed_month, round(total, digits))
        if updated != row:
            revised.append(updated)
    return revised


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


def _month_of(start: datetime) -> tuple[int, int]:
    """
    Retorna o ano e o mês de uma linha, seja qual for o fuso em que foi gravada.

    A meia-noite local que inicia um mês fica a menos de um dia do começo dele em UTC.
    Sem isso, uma mudança de fuso no Home Assistant duplicaria os meses guardados.
    """
    day_after = dt_util.as_utc(start) + timedelta(days=1)
    return day_after.year, day_after.month
