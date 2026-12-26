"""Importação para as estatísticas de longo prazo dos meses que o portal mantém."""

from typing import TYPE_CHECKING

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    statistics_during_period,
)
from homeassistant.const import UnitOfEnergy
from homeassistant.helpers.translation import async_get_cached_translations
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify
from homeassistant.util.unit_conversion import EnergyConverter

from ..const import CURRENCY_BRAZILIAN_REAL, DOMAIN, LOGGER
from .billed_month import EnelSpBilledMonth
from .revision import revise_series
from .series_row import EnelSpSeriesRow

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from homeassistant.core import HomeAssistant

    from ..models import EnelSpBill, EnelSpInstallationData

_ENERGY_DIGITS = 3
_COST_DIGITS = 2


class EnelSpStatisticsImporter:
    """
    Importa os meses faturados de cada instalação como estatísticas externas.

    O estado de um sensor carrega apenas a conta mais recente, enquanto o portal mantém
    treze meses de histórico. As estatísticas de longo prazo são onde o Home Assistant
    guarda esse tipo de histórico: elas alimentam o painel de energia e o card de
    gráfico de estatísticas. Cada instalação recebe ``enel_sp:<number>_energy`` em kWh,
    com a leitura do medidor como estado, e ``enel_sp:<number>_cost`` em BRL, nomeadas
    com a instalação e o sensor correspondente. Cada importação confere todos os meses
    que o portal mantém, então um mês corrigido ou publicado com atraso acerta a série,
    e um ajuste que o usuário fez nas somas é mantido.
    Os metadados são enviados a cada atualização para que as séries acompanhem uma
    instalação renomeada ou uma troca de idioma.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        """Vincula o importador à instância do Home Assistant em execução."""
        self._hass = hass

    async def async_import(
        self,
        installations: Mapping[str, EnelSpInstallationData],
        previous: Mapping[str, EnelSpInstallationData],
    ) -> None:
        """Importa todas as instalações; ``previous`` são as da consulta anterior."""
        for number, data in installations.items():
            known = previous.get(number)
            await self._async_import_installation(data, known.bills if known else ())

    async def _async_import_installation(
        self, data: EnelSpInstallationData, previous_bills: tuple[EnelSpBill, ...]
    ) -> None:
        """Acerta as duas séries de uma instalação com as contas dela."""
        prefix = f"{DOMAIN}:{slugify(data.installation.number)}"
        name = data.installation.name
        await self._async_import_series(
            self._metadata(
                f"{prefix}_energy",
                f"{name} {self._sensor_name('bill_consumption')}",
                unit_class=EnergyConverter.UNIT_CLASS,
                unit=UnitOfEnergy.KILO_WATT_HOUR,
            ),
            _billed_energy(data.bills),
            _billed_energy(previous_bills),
            digits=_ENERGY_DIGITS,
        )
        await self._async_import_series(
            self._metadata(
                f"{prefix}_cost",
                f"{name} {self._sensor_name('bill_amount')}",
                unit_class=None,
                unit=CURRENCY_BRAZILIAN_REAL,
            ),
            _billed_cost(data.bills),
            _billed_cost(previous_bills),
            digits=_COST_DIGITS,
        )

    async def _async_import_series(
        self,
        metadata: StatisticMetaData,
        billed: Iterable[EnelSpBilledMonth],
        previously_billed: Iterable[EnelSpBilledMonth],
        *,
        digits: int,
    ) -> None:
        """Grava só o que muda na série, e sempre os metadados dela."""
        stored = await self._async_stored_rows(metadata["statistic_id"])
        rows = revise_series(stored, billed, previously_billed, digits=digits)
        if rows:
            LOGGER.debug("Importing %d months of statistics", len(rows))
        async_add_external_statistics(
            self._hass, metadata, [_statistic_data(row) for row in rows]
        )

    async def _async_stored_rows(self, statistic_id: str) -> list[EnelSpSeriesRow]:
        """Retorna todas as linhas guardadas da série, uma por mês."""
        series = await get_instance(self._hass).async_add_executor_job(
            statistics_during_period,
            self._hass,
            dt_util.utc_from_timestamp(0),
            None,
            {statistic_id},
            "hour",
            None,
            {"state", "sum"},
        )
        return [
            EnelSpSeriesRow(
                start=dt_util.utc_from_timestamp(row["start"]),
                state=row.get("state"),
                total=row.get("sum") or 0.0,
            )
            for row in series.get(statistic_id, [])
        ]

    def _sensor_name(self, translation_key: str) -> str:
        """Retorna o nome traduzido de um dos sensores da integração."""
        translations = async_get_cached_translations(
            self._hass, self._hass.config.language, "entity", DOMAIN
        )
        return translations.get(
            f"component.{DOMAIN}.entity.sensor.{translation_key}.name",
            translation_key,
        )

    def _metadata(
        self,
        statistic_id: str,
        name: str,
        *,
        unit_class: str | None,
        unit: str,
    ) -> StatisticMetaData:
        """Descreve uma série para o recorder."""
        return StatisticMetaData(
            mean_type=StatisticMeanType.NONE,
            has_sum=True,
            name=name,
            source=DOMAIN,
            statistic_id=statistic_id,
            unit_class=unit_class,
            unit_of_measurement=unit,
        )


def _billed_energy(bills: Iterable[EnelSpBill]) -> list[EnelSpBilledMonth]:
    """Retorna o consumo dos meses em que ele é conhecido."""
    return [
        EnelSpBilledMonth(
            start=dt_util.start_of_local_day(bill.period_start),
            value=bill.consumption,
            state=bill.meter_reading,
        )
        for bill in bills
        if bill.consumption is not None
    ]


def _billed_cost(bills: Iterable[EnelSpBill]) -> list[EnelSpBilledMonth]:
    """Retorna o valor dos meses em que ele é conhecido."""
    return [
        EnelSpBilledMonth(
            start=dt_util.start_of_local_day(bill.period_start),
            value=bill.amount,
            state=bill.amount,
        )
        for bill in bills
        if bill.amount is not None
    ]


def _statistic_data(row: EnelSpSeriesRow) -> StatisticData:
    """Passa uma linha para o formato que o recorder importa."""
    data = StatisticData(start=row.start, sum=row.total)
    if row.state is not None:
        data["state"] = row.state
    return data
