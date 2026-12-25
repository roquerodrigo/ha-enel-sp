"""Parser dos acionamentos de bandeira tarifária."""

from datetime import date
from typing import TYPE_CHECKING

from ...api.parsers import read_text
from ...models import EnelSpBandeiraTarifariaSurcharge
from .rate import read_rate

if TYPE_CHECKING:
    from ...models import JsonObject


def parse_bandeira_tarifaria_surcharges(
    records: list[JsonObject],
) -> tuple[EnelSpBandeiraTarifariaSurcharge, ...]:
    """Monta os adicionais de cada mês, em BRL/kWh."""
    return tuple(_parse_surcharge(record) for record in records)


def _parse_surcharge(record: JsonObject) -> EnelSpBandeiraTarifariaSurcharge:
    return EnelSpBandeiraTarifariaSurcharge(
        month=date.fromisoformat(read_text(record.get("DatCompetencia"))),
        name=read_text(record.get("NomBandeiraAcionada")),
        rate=read_rate(record.get("VlrAdicionalBandeira")),
    )
