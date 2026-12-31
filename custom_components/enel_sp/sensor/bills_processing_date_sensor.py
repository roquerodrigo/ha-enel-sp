"""Sensor que expõe quando a Enel atualizou o histórico das contas."""

from typing import TYPE_CHECKING

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.util import dt as dt_util

from ..entities import EnelSpEntity

if TYPE_CHECKING:
    from datetime import datetime


class EnelSpBillsProcessingDateSensor(EnelSpEntity, SensorEntity):
    """
    Dia em que a Enel atualizou o histórico de onde saem as contas.

    A consulta ao portal pode dar certo e ainda assim devolver um histórico antigo;
    este sensor parado, com a última consulta em dia, é o sinal de que uma conta nova
    pode estar faltando.

    Reportado como um timestamp à meia-noite local, e não como uma data simples, para
    que o front-end o mostre no idioma do usuário.
    """

    _attr_icon = "mdi:calendar-sync-outline"
    _attr_translation_key = "bills_processing_date"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def unique_id(self) -> str:
        """Retorna um id único derivado da config entry e da instalação."""
        entry_id = self.coordinator.config_entry.entry_id

        return f"{entry_id}_{self._installation.number}_bills_processing_date"

    @property
    def native_value(self) -> datetime | None:
        """Retorna o dia do processamento da conta mais recente à meia-noite local."""
        bill = self.latest_bill

        if bill is None or bill.processed_on is None:
            return None

        return dt_util.start_of_local_day(bill.processed_on)
