"""Parser dos acionamentos de bandeira tarifária."""

from typing import TYPE_CHECKING

from ...api.parsers import parse_rows, read_text
from ...models import EnelSpBandeiraTarifariaSurcharge
from .values import read_date, read_rate

if TYPE_CHECKING:
    from ...models import JsonObject, JsonValue


def parse_bandeira_tarifaria_surcharges(
    records: JsonValue,
) -> tuple[EnelSpBandeiraTarifariaSurcharge, ...]:
    """Monta os adicionais de cada mês, em BRL/kWh."""
    return tuple(
        parse_rows(
            records,
            _parse_surcharge,
            key="DatCompetencia",
            what="the ANEEL bandeiras tarifárias",
        )
    )


def _parse_surcharge(record: JsonObject) -> EnelSpBandeiraTarifariaSurcharge | None:
    """Monta um adicional, ou None quando falta o mês ou o valor dele."""
    month = read_date(record.get("DatCompetencia"))
    rate = read_rate(record.get("VlrAdicionalBandeira"))
    if month is None or rate is None:
        return None
    return EnelSpBandeiraTarifariaSurcharge(
        month=month, name=read_text(record.get("NomBandeiraAcionada")), rate=rate
    )
