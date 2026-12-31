"""Formato salvo de uma conta."""

from typing import NotRequired, TypedDict


class EnelSpStoredBill(TypedDict):
    """Conta como fica em disco, com as datas em ISO 8601."""

    year: int
    month: int
    amount: float | None
    consumption: float | None
    days: int | None
    daily_consumption: float | None
    due_date: str | None
    status_text: str
    meter_reading: float | None
    icms: float | None
    icms_rate: float | None
    energy_amount: float | None
    taxes: float | None
    interest: float | None
    processed_on: NotRequired[str | None]
