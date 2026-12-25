"""Parser das tarifas homologadas."""

from datetime import date
from typing import TYPE_CHECKING

from ...api.parsers import read_text
from ...models import EnelSpAneelTariff
from .rate import read_rate

if TYPE_CHECKING:
    from ...models import JsonObject


def parse_tariffs(records: list[JsonObject]) -> tuple[EnelSpAneelTariff, ...]:
    """Monta as tarifas, em BRL/kWh."""
    return tuple(_parse_tariff(record) for record in records)


def _parse_tariff(record: JsonObject) -> EnelSpAneelTariff:
    return EnelSpAneelTariff(
        subgroup=read_text(record.get("DscSubGrupo")),
        consumer_class=read_text(record.get("DscClasse")),
        subclass=read_text(record.get("DscSubClasse")),
        distribution_rate=read_rate(record.get("VlrTUSD")),
        energy_rate=read_rate(record.get("VlrTE")),
        valid_from=date.fromisoformat(read_text(record.get("DatInicioVigencia"))),
        valid_until=date.fromisoformat(read_text(record.get("DatFimVigencia"))),
        resolution=read_text(record.get("DscREH")),
    )
