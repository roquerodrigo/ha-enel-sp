"""Integração Enel São Paulo para o Home Assistant."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import TYPE_CHECKING, cast

from homeassistant.const import CONF_SCAN_INTERVAL, Platform
from homeassistant.helpers.aiohttp_client import (
    async_create_clientsession,
    async_get_clientsession,
)
from homeassistant.loader import async_get_loaded_integration

from .aneel_api import EnelSpAneelApiClient
from .api import EnelSpApiClient
from .const import DEFAULT_SCAN_INTERVAL_SECONDS, DOMAIN
from .coordinator import EnelSpDataUpdateCoordinator
from .data import EnelSpData
from .snapshot_store import EnelSpSnapshotStore
from .tariff_coordinator import EnelSpTariffUpdateCoordinator
from .token_store import EnelSpTokenStore

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.device_registry import DeviceEntry

    from .data import EnelSpConfigData, EnelSpConfigEntry, EnelSpPayload

PLATFORMS: list[Platform] = [Platform.SENSOR]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EnelSpConfigEntry,
) -> bool:
    """Configura a Enel São Paulo a partir de uma config entry."""
    config = cast("EnelSpConfigData", entry.data)
    scan_interval_seconds: int = int(
        entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_SECONDS),
    )
    coordinator = EnelSpDataUpdateCoordinator(
        hass=hass,
        scan_interval=timedelta(seconds=scan_interval_seconds),
        config_entry=entry,
    )
    tariff_coordinator = EnelSpTariffUpdateCoordinator(
        hass=hass,
        client=EnelSpAneelApiClient(async_get_clientsession(hass)),
        config_entry=entry,
    )
    token_store = EnelSpTokenStore(hass, entry.entry_id)
    # O provedor de identidade guarda a sessão de login em cookies, então a
    # entry precisa de uma sessão com cookie jar próprio em vez da
    # compartilhada; o Home Assistant a desvincula quando a entry é descarregada.
    entry.runtime_data = EnelSpData(
        client=EnelSpApiClient(
            username=config["username"],
            password=config["password"],
            session=async_create_clientsession(hass),
            tokens=await token_store.async_load(),
            on_tokens_changed=token_store.async_save,
        ),
        integration=async_get_loaded_integration(hass, entry.domain),
        coordinator=coordinator,
        tariff_coordinator=tariff_coordinator,
        snapshot_store=EnelSpSnapshotStore(hass, entry.entry_id),
    )

    # As tarifas só refinam o preço da energia; uma ANEEL fora do ar não pode
    # impedir o setup das contas, então a primeira atualização não é obrigatória.
    await asyncio.gather(
        coordinator.async_restore_or_first_refresh(),
        tariff_coordinator.async_refresh(),
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))

    return True


async def async_unload_entry(
    hass: HomeAssistant,
    entry: EnelSpConfigEntry,
) -> bool:
    """Trata a remoção de uma entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(
    hass: HomeAssistant,
    entry: EnelSpConfigEntry,
) -> None:
    """Apaga os dados do portal e a sessão salvos para a entry removida."""
    await asyncio.gather(
        EnelSpSnapshotStore(hass, entry.entry_id).async_remove(),
        EnelSpTokenStore(hass, entry.entry_id).async_remove(),
    )


async def async_reload_entry(
    hass: HomeAssistant,
    entry: EnelSpConfigEntry,
) -> None:
    """Recarrega a config entry."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_remove_config_entry_device(
    hass: HomeAssistant,  # noqa: ARG001 -- parte da assinatura que o HA chama
    entry: EnelSpConfigEntry,
    device_entry: DeviceEntry,
) -> bool:
    """Permite excluir instalações que o portal não lista mais para esta conta."""
    payload: EnelSpPayload | None = entry.runtime_data.coordinator.data
    listed_identifiers = {
        (DOMAIN, f"{entry.entry_id}_{number}")
        for number in (payload.installations if payload else {})
    }
    return not (listed_identifiers & device_entry.identifiers)
