"""Conversão entre o payload do portal e o formato salvo em disco."""

from dataclasses import asdict
from datetime import date, datetime
from typing import TYPE_CHECKING, cast

from ...models import (
    EnelSpAccount,
    EnelSpBill,
    EnelSpBillComposition,
    EnelSpInstallation,
    EnelSpInstallationData,
    EnelSpPayload,
    EnelSpTariffFlag,
)

if TYPE_CHECKING:
    from .bill import EnelSpStoredBill
    from .bill_composition import EnelSpStoredBillComposition
    from .installation import EnelSpStoredInstallation
    from .payload import EnelSpStoredPayload

_UNKNOWN_TARIFF_FLAG = "unknown"


def write_payload(payload: EnelSpPayload) -> EnelSpStoredPayload:
    """Transforma o payload no formato salvo."""
    return {
        "account": {
            "enel_id": payload.account.enel_id,
            "name": payload.account.name,
            "tariff_flag": payload.account.tariff_flag or _UNKNOWN_TARIFF_FLAG,
            "installations": [
                _write_installation(installation)
                for installation in payload.account.installations
            ],
        },
        "installations": [
            {
                "installation": _write_installation(data.installation),
                "bills": [_write_bill(bill) for bill in data.bills],
                "compositions": [
                    cast("EnelSpStoredBillComposition", asdict(composition))
                    for composition in data.compositions
                ],
            }
            for data in payload.installations.values()
        ],
        "fetched_at": payload.fetched_at.isoformat() if payload.fetched_at else None,
    }


def _write_installation(installation: EnelSpInstallation) -> EnelSpStoredInstallation:
    return cast("EnelSpStoredInstallation", asdict(installation))


def _write_bill(bill: EnelSpBill) -> EnelSpStoredBill:
    stored = cast("EnelSpStoredBill", asdict(bill))
    stored["due_date"] = bill.due_date.isoformat() if bill.due_date else None
    stored["processed_on"] = (
        bill.processed_on.isoformat() if bill.processed_on else None
    )

    return stored


def read_payload(stored: EnelSpStoredPayload) -> EnelSpPayload:
    """Reconstrói o payload salvo."""
    account = stored["account"]
    fetched_at = stored.get("fetched_at")
    installations = (
        EnelSpInstallationData(
            installation=EnelSpInstallation(**data["installation"]),
            bills=tuple(_read_bill(bill) for bill in data["bills"]),
            compositions=tuple(
                EnelSpBillComposition(**composition)
                for composition in data["compositions"]
            ),
        )
        for data in stored["installations"]
    )

    return EnelSpPayload(
        account=EnelSpAccount(
            enel_id=account["enel_id"],
            name=account["name"],
            tariff_flag=None
            if account["tariff_flag"] == _UNKNOWN_TARIFF_FLAG
            else EnelSpTariffFlag(account["tariff_flag"]),
            installations=tuple(
                EnelSpInstallation(**installation)
                for installation in account["installations"]
            ),
        ),
        installations={data.installation.number: data for data in installations},
        fetched_at=datetime.fromisoformat(fetched_at) if fetched_at else None,
    )


def _read_bill(stored: EnelSpStoredBill) -> EnelSpBill:
    due_date = stored["due_date"]
    processed_on = stored.get("processed_on")

    return EnelSpBill(
        year=stored["year"],
        month=stored["month"],
        amount=stored["amount"],
        consumption=stored["consumption"],
        days=stored["days"],
        daily_consumption=stored["daily_consumption"],
        due_date=date.fromisoformat(due_date) if due_date else None,
        status_text=stored["status_text"],
        meter_reading=stored["meter_reading"],
        icms=stored["icms"],
        icms_rate=stored["icms_rate"],
        energy_amount=stored["energy_amount"],
        taxes=stored["taxes"],
        interest=stored["interest"],
        processed_on=date.fromisoformat(processed_on) if processed_on else None,
    )
