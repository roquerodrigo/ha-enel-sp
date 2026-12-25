"""Coordinator das tarifas e bandeiras publicadas pela ANEEL."""

from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from ..api import EnelSpApiClientError
from ..const import DOMAIN, LOGGER, TARIFF_UPDATE_INTERVAL_SECONDS

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from ..aneel import EnelSpAneelApiClient
    from ..models import EnelSpConfigEntry, EnelSpTariffCatalog


class EnelSpTariffCoordinator(DataUpdateCoordinator["EnelSpTariffCatalog"]):
    """Coordinator que mantém as tarifas homologadas e as bandeiras da ANEEL."""

    config_entry: EnelSpConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: EnelSpConfigEntry,
        client: EnelSpAneelApiClient,
    ) -> None:
        """Inicializa."""
        super().__init__(
            hass=hass,
            logger=LOGGER,
            name=f"{DOMAIN}_tariffs",
            update_interval=timedelta(seconds=TARIFF_UPDATE_INTERVAL_SECONDS),
            always_update=False,
            config_entry=config_entry,
        )
        self._client = client

    async def _async_update_data(self) -> EnelSpTariffCatalog:
        """
        Busca o catálogo, mantendo o último conhecido se a ANEEL falhar.

        Tarifas mudam uma vez por ano e bandeiras uma vez por mês, então o catálogo
        anterior continua correto durante uma indisponibilidade do portal da ANEEL.
        """
        try:
            return await self._client.async_get_catalog()
        except EnelSpApiClientError as exception:
            last_known_catalog: EnelSpTariffCatalog | None = self.data
            if last_known_catalog is None:
                raise UpdateFailed(
                    translation_domain=DOMAIN,
                    translation_key="tariffs_update_failed",
                    translation_placeholders={"error": str(exception)},
                ) from exception
            LOGGER.debug("Serving the last known ANEEL tariffs: %s", exception)
            return last_known_catalog
