"""Parser das tarifas homologadas."""

from typing import TYPE_CHECKING

from ...api.parsers import parse_rows, read_text
from ...models import EnelSpAneelTariff
from .values import read_date, read_rate

if TYPE_CHECKING:
    from ...models import JsonObject, JsonValue


def parse_tariffs(records: JsonValue) -> tuple[EnelSpAneelTariff, ...]:
    """Monta as tarifas, em BRL/kWh."""
    return tuple(
        parse_rows(
            records,
            _parse_tariff,
            key="DatInicioVigencia",
            what="the ANEEL tariffs",
        )
    )


def _parse_tariff(record: JsonObject) -> EnelSpAneelTariff | None:
    """Monta uma tarifa, ou None quando falta um valor ou uma data dela."""
    distribution_rate = read_rate(record.get("VlrTUSD"))
    energy_rate = read_rate(record.get("VlrTE"))
    valid_from = read_date(record.get("DatInicioVigencia"))
    valid_until = read_date(record.get("DatFimVigencia"))
    if (
        distribution_rate is None
        or energy_rate is None
        or valid_from is None
        or valid_until is None
    ):
        return None
    return EnelSpAneelTariff(
        subgroup=read_text(record.get("DscSubGrupo")),
        consumer_class=read_text(record.get("DscClasse")),
        subclass=read_text(record.get("DscSubClasse")),
        distribution_rate=distribution_rate,
        energy_rate=energy_rate,
        valid_from=valid_from,
        valid_until=valid_until,
        resolution=read_text(record.get("DscREH")),
    )
