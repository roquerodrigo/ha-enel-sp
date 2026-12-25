"""Parser da composição do valor das contas."""

import re
from typing import TYPE_CHECKING

from ...models import EnelSpBillComposition
from .json_values import read_number, read_text
from .rows import parse_rows

if TYPE_CHECKING:
    from ...models import JsonObject

_BILLING_PERIOD = re.compile(r"^(0[1-9]|1[0-2])/([1-9]\d{3})$")


def parse_bill_compositions(body: JsonObject) -> tuple[EnelSpBillComposition, ...]:
    """Monta a composição de cada conta do ``validatecomposicaofatura``."""
    return tuple(
        parse_rows(
            body.get("ET_COMPOSICAO"),
            _parse_composition,
            key="BILLING_PERIOD",
            what="the bill composition",
        )
    )


def _parse_composition(row: JsonObject) -> EnelSpBillComposition | None:
    """Monta uma composição, ou None quando a linha não diz de que mês ela é."""
    period = _BILLING_PERIOD.match(read_text(row.get("BILLING_PERIOD")))
    if period is None:
        return None
    return EnelSpBillComposition(
        year=int(period.group(2)),
        month=int(period.group(1)),
        energy=read_number(row.get("ENERGIA")),
        distribution=read_number(row.get("DISTRIBUICAO")),
        transmission=read_number(row.get("TRANSMISSAO")),
        sector_charges=read_number(row.get("ENCARGOS")),
        losses=read_number(row.get("PERDAS")),
        taxes=read_number(row.get("TRIBUTOS")),
        other_items=read_number(row.get("DEMAIS_ITENS")),
    )
