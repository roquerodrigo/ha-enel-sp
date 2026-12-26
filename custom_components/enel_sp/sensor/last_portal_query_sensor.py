"""Sensor que expõe quando o portal entregou os dados pela última vez."""

from typing import TYPE_CHECKING

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory

from ..entities import EnelSpEntity

if TYPE_CHECKING:
    from datetime import datetime


class EnelSpLastPortalQuerySensor(EnelSpEntity, SensorEntity):
    """
    Instante da última consulta bem-sucedida ao portal.

    Durante uma indisponibilidade as demais entidades continuam com os últimos
    valores conhecidos; este sensor para no instante em que eles foram obtidos, e é
    por ele que se percebe que os dados estão desatualizados.
    """

    _attr_icon = "mdi:cloud-check-outline"
    _attr_translation_key = "last_portal_query"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def unique_id(self) -> str:
        """Retorna um id único derivado da config entry e da instalação."""
        entry_id = self.coordinator.config_entry.entry_id
        return f"{entry_id}_{self._installation.number}_last_portal_query"

    @property
    def native_value(self) -> datetime | None:
        """Retorna quando o portal entregou os dados em uso."""
        data = self.installation_data
        if data is not None and data.fetched_at is not None:
            return data.fetched_at
        return self.payload.fetched_at
