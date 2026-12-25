"""Formato salvo da composição de uma conta."""

from typing import TypedDict


class EnelSpStoredBillComposition(TypedDict):
    """Composição de uma conta como fica em disco."""

    year: int
    month: int
    energy: float | None
    distribution: float | None
    transmission: float | None
    sector_charges: float | None
    losses: float | None
    taxes: float | None
    other_items: float | None
