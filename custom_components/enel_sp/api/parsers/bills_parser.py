"""Parser do histórico de contas."""

import re
from datetime import date
from typing import TYPE_CHECKING

from ...const import LOGGER
from ...models import EnelSpBill
from .json_values import read_charge, read_number, read_text
from .rows import parse_rows

if TYPE_CHECKING:
    from ...models import JsonObject, JsonValue

_BILLING_PERIOD = re.compile(r"^([1-9]\d{3})/(0[1-9]|1[0-2])$")
_SERVICE_DATE = re.compile(r"^(\d{4})(\d{2})(\d{2})$")


def parse_bills(body: JsonObject) -> tuple[EnelSpBill, ...]:
    """Monta as contas do ``usagehistory``, da mais antiga à mais nova."""
    bills = parse_rows(
        body.get("ET_HISTORICO"),
        _parse_bill,
        key="BILLING_PERIOD",
        what="the usage history",
    )

    return tuple(sorted(bills, key=lambda bill: (bill.year, bill.month)))


def _parse_bill(row: JsonObject) -> EnelSpBill | None:
    """Monta uma conta, ou None quando a linha não diz de que mês ela é."""
    period = _BILLING_PERIOD.match(read_text(row.get("BILLING_PERIOD")))
    if period is None:
        return None

    days = read_number(row.get("VALOR_DIAS"))

    return EnelSpBill(
        year=int(period.group(1)),
        month=int(period.group(2)),
        amount=read_number(row.get("VALOR_TOTAL"), 2),
        consumption=read_number(row.get("VALOR_CONSUMO")),
        days=None if days is None else int(days),
        daily_consumption=read_number(row.get("VALOR_CONSUMO_DIA"), 3),
        due_date=_parse_date(row.get("VENCIMENTO")),
        status_text=read_text(row.get("STATUS")),
        meter_reading=read_number(row.get("VALOR_LEIT_PER1")),
        icms=read_charge(row.get("VALOR_ICMS_FAT"), 2),
        icms_rate=read_charge(row.get("VALOR_ICMS")),
        energy_amount=read_number(row.get("VALOR_DIAS_FAT"), 2),
        taxes=read_charge(row.get("VALOR_IMPO"), 2),
        interest=read_number(row.get("VALOR_JUROS"), 2),
        processed_on=_parse_date(row.get("DATA_PROC")),
    )


def _parse_date(value: JsonValue) -> date | None:
    """Lê uma data ``YYYYMMDD``; brancos e zeros significam sem data."""
    match = _SERVICE_DATE.match(read_text(value))
    if match is None or match.group(1) == "0000":
        return None

    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        LOGGER.debug("Ignored a date that does not exist")

        return None
