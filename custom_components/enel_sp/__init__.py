"""Integração Enel São Paulo para o Home Assistant."""

import asyncio
from datetime import timedelta
from typing import TYPE_CHECKING, cast

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_SCAN_INTERVAL, Platform
from homeassistant.helpers.aiohttp_client import (
    async_create_clientsession,
    async_get_clientsession,
)

from .aneel import EnelSpAneelApiClient
from .api import EnelSpApiClient
from .const import DEFAULT_SCAN_INTERVAL_SECONDS
from .coordinators import EnelSpPortalCoordinator, EnelSpTariffCoordinator
from .entities import installation_identifier
from .models import EnelSpData
from .storage import EnelSpSnapshotStore, EnelSpTokenStore

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.device_registry import AnyDeviceEntry

    from .models import EnelSpConfigData, EnelSpConfigEntry, EnelSpOptionsData

PLATFORMS: tuple[Platform, ...] = (Platform.SENSOR,)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EnelSpConfigEntry,
) -> bool:
    """Configura a Enel São Paulo a partir de uma config entry."""
    config = cast("EnelSpConfigData", entry.data)
    options = cast("EnelSpOptionsData", entry.options)
    token_store = EnelSpTokenStore(hass, entry.entry_id)
    coordinator = EnelSpPortalCoordinator(
        hass=hass,
        config_entry=entry,
        client=EnelSpApiClient(
            username=config["username"],
            password=config["password"],
            # O provedor de identidade guarda a sessão de login em cookies, que não
            # podem ir para a sessão compartilhada.
            session=async_create_clientsession(hass),
            tokens=await token_store.async_load(),
            on_tokens_changed=token_store.async_save,
        ),
        snapshot_store=EnelSpSnapshotStore(hass, entry.entry_id),
        scan_interval=timedelta(
            seconds=options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_SECONDS)
        ),
    )
    tariff_coordinator = EnelSpTariffCoordinator(
        hass=hass,
        config_entry=entry,
        client=EnelSpAneelApiClient(async_get_clientsession(hass)),
    )
    await coordinator.async_restore_or_first_refresh()
    # As tarifas só refinam o preço da energia; uma ANEEL fora do ar não pode
    # impedir o setup das contas, então a primeira atualização não é obrigatória.
    await tariff_coordinator.async_refresh()

    entry.runtime_data = EnelSpData(
        coordinator=coordinator, tariff_coordinator=tariff_coordinator
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant,
    entry: EnelSpConfigEntry,
) -> bool:
    """Descarrega uma config entry."""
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


async def async_remove_config_entry_device(
    hass: HomeAssistant,  # noqa: ARG001 -- parte da assinatura que o Home Assistant chama
    entry: EnelSpConfigEntry,
    device_entry: AnyDeviceEntry,
) -> bool:
    """
    Permite excluir instalações que o portal não lista mais para esta conta.

    Uma entry descarregada não diz o que o portal lista; o dispositivo de uma
    instalação que continua lá volta quando ela é carregada.
    """
    listed = (
        entry.runtime_data.coordinator.data.account.active_installations
        if entry.state is ConfigEntryState.LOADED
        else ()
    )
    return not device_entry.identifiers & {
        installation_identifier(entry.entry_id, installation.number)
        for installation in listed
    }
