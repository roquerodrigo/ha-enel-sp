"""Formato salvo da composição de uma conta."""

from typing import TypedDict


class EnelSpStoredBillComposition(TypedDict):
    """Composição de uma conta como fica em disco."""

    year: int
    month: int
    energy: float
    distribution: float
    transmission: float
    sector_charges: float
    losses: float
    taxes: float
    other_items: float
