"""Plataforma de sensores do enel_sp."""

from typing import TYPE_CHECKING

from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr

from ..entities import installation_identifier
from .bill_amount_sensor import EnelSpBillAmountSensor
from .bill_consumption_sensor import EnelSpBillConsumptionSensor
from .bill_due_date_sensor import EnelSpBillDueDateSensor
from .bill_status_sensor import EnelSpBillStatusSensor
from .bills_processing_date_sensor import EnelSpBillsProcessingDateSensor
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
    from ..models import EnelSpConfigEntry, EnelSpInstallation

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EnelSpConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Configura os sensores de cada instalação, conforme o portal as lista."""
    coordinator = entry.runtime_data.coordinator
    devices = dr.async_get(hass)
    followed_numbers: set[str] = set()

    @callback
    def _has_device(number: str) -> bool:
        identifier = installation_identifier(entry.entry_id, number)

        return (
            devices.async_get_device_by_identifier(identifier, entry.entry_id)
            is not None
        )

    @callback
    def _async_add_new_installations() -> None:
        listed = coordinator.data.installations
        # Sem isto, uma instalação que o usuário excluiu não voltaria quando o portal
        # tornasse a listá-la.
        followed_numbers.difference_update(
            [
                number
                for number in followed_numbers - listed.keys()
                if not _has_device(number)
            ]
        )
        new_numbers = listed.keys() - followed_numbers
        followed_numbers.update(new_numbers)
        async_add_entities(
            entity
            for number, data in listed.items()
            if number in new_numbers
            for entity in _entities_for_installation(coordinator, data.installation)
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
        EnelSpBillsProcessingDateSensor(coordinator, installation),
        EnelSpEnergyPriceSensor(coordinator, installation),
        EnelSpLastPortalQuerySensor(coordinator, installation),
        EnelSpMeterReadingSensor(coordinator, installation),
        EnelSpOpenBillsAmountSensor(coordinator, installation),
        EnelSpOpenBillsCountSensor(coordinator, installation),
        EnelSpTariffFlagSensor(coordinator, installation),
    )
