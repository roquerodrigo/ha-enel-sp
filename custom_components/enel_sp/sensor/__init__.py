"""Plataforma de sensores do enel_sp."""

from typing import TYPE_CHECKING

from homeassistant.core import callback

from .bill_amount_sensor import EnelSpBillAmountSensor
from .bill_consumption_sensor import EnelSpBillConsumptionSensor
from .bill_due_date_sensor import EnelSpBillDueDateSensor
from .bill_status_sensor import EnelSpBillStatusSensor
from .energy_price_sensor import EnelSpEnergyPriceSensor
from .last_portal_query_sensor import EnelSpLastPortalQuerySensor
from .meter_reading_sensor import EnelSpMeterReadingSensor
from .open_bills_amount_sensor import EnelSpOpenBillsAmountSensor
from .open_bills_count_sensor import EnelSpOpenBillsCountSensor
from .tariff_flag_sensor import EnelSpTariffFlagSensor

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from ..coordinators import EnelSpPortalCoordinator
    from ..entities import EnelSpEntity
    from ..models import EnelSpConfigEntry, EnelSpInstallation, EnelSpPayload

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: EnelSpConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Configura a plataforma de sensores, adicionando instalações conforme o portal."""
    coordinator = entry.runtime_data.coordinator
    known_numbers: set[str] = set()

    @callback
    def _async_add_new_installations() -> None:
        payload: EnelSpPayload | None = coordinator.data
        if payload is None:
            return
        new_installations = [
            data.installation
            for number, data in payload.installations.items()
            if number not in known_numbers
        ]
        if not new_installations:
            return
        known_numbers.update(installation.number for installation in new_installations)
        async_add_entities(
            [
                entity
                for installation in new_installations
                for entity in _entities_for_installation(coordinator, installation)
            ],
        )

    _async_add_new_installations()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_new_installations))


def _entities_for_installation(
    coordinator: EnelSpPortalCoordinator,
    installation: EnelSpInstallation,
) -> tuple[EnelSpEntity, ...]:
    """Retorna os sensores que toda instalação expõe."""
    return (
        EnelSpBillAmountSensor(coordinator, installation),
        EnelSpBillConsumptionSensor(coordinator, installation),
        EnelSpBillDueDateSensor(coordinator, installation),
        EnelSpBillStatusSensor(coordinator, installation),
        EnelSpEnergyPriceSensor(coordinator, installation),
        EnelSpLastPortalQuerySensor(coordinator, installation),
        EnelSpMeterReadingSensor(coordinator, installation),
        EnelSpOpenBillsAmountSensor(coordinator, installation),
        EnelSpOpenBillsCountSensor(coordinator, installation),
        EnelSpTariffFlagSensor(coordinator, installation),
    )
