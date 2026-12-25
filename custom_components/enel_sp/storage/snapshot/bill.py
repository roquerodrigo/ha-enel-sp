"""Formato salvo de uma conta."""

from typing import TypedDict


class EnelSpStoredBill(TypedDict):
    """Conta como fica em disco, com a data em ISO 8601."""

    year: int
    month: int
    amount: float
    consumption: float
    days: int
    daily_consumption: float
    due_date: str | None
    status_text: str
    meter_reading: float
    icms: float
    icms_rate: float
    energy_amount: float
    taxes: float
    interest: float
