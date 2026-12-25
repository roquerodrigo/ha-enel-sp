"""Sensor que expõe a bandeira tarifária em vigor para a conta do cliente."""

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity

from ..entities import EnelSpEntity
from ..models import EnelSpTariffFlag

_OPTIONS = [item.value for item in EnelSpTariffFlag]


class EnelSpTariffFlagSensor(EnelSpEntity, SensorEntity):
    """Bandeira tarifária que a ANEEL aplica neste mês."""

    _attr_icon = "mdi:flag-variant"
    _attr_translation_key = "tariff_flag"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = _OPTIONS

    @property
    def unique_id(self) -> str:
        """Retorna um id único derivado da config entry e da instalação."""
        entry_id = self.coordinator.config_entry.entry_id
        return f"{entry_id}_{self._installation.number}_tariff_flag"

    @property
    def native_value(self) -> str | None:
        """Retorna a bandeira tarifária da conta do cliente."""
        payload = self.payload
        return None if payload is None else payload.account.tariff_flag.value
