"""Parser da composição do valor das contas."""

import re
from typing import TYPE_CHECKING

from ...models import EnelSpBillComposition
from .json_values import read_number, read_objects, read_text

if TYPE_CHECKING:
    from ...models import JsonObject

_BILLING_PERIOD = re.compile(r"^(\d{2})/(\d{4})$")


def parse_bill_compositions(body: JsonObject) -> tuple[EnelSpBillComposition, ...]:
    """Monta a composição de cada conta do ``validatecomposicaofatura``."""
    return tuple(
        composition
        for row in read_objects(body.get("ET_COMPOSICAO"))
        if (composition := _parse_composition(row)) is not None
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
