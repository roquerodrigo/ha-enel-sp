from __future__ import annotations

from datetime import timedelta
from unittest.mock import MagicMock, patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.enel_sp import (
    async_reload_entry,
    async_remove_config_entry_device,
)
from custom_components.enel_sp.const import DEFAULT_SCAN_INTERVAL_SECONDS, DOMAIN
from custom_components.enel_sp.data import EnelSpTokens
from custom_components.enel_sp.exceptions import EnelSpApiClientError
from custom_components.enel_sp.snapshot_store import EnelSpSnapshotStore
from custom_components.enel_sp.token_store import EnelSpTokenStore


async def test_setup_entry_loads_successfully(hass, setup_integration):
    assert setup_integration.state == ConfigEntryState.LOADED


async def test_setup_entry_creates_sensors_for_active_installations(
    hass, setup_integration
):
    assert len(hass.states.async_all("sensor")) == 10


async def test_setup_entry_registers_update_listener(hass, setup_integration):
    assert len(setup_integration.update_listeners) == 1


async def test_setup_entry_gives_the_client_a_dedicated_session(
    recorder_mock, hass, mock_api_client, enable_custom_integrations
):
    session = MagicMock()
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"username": "user", "password": "pass"},
        unique_id="user",
    )
    entry.add_to_hass(hass)
    with (
        patch(
            "custom_components.enel_sp.async_create_clientsession",
            return_value=session,
        ) as create_session,
        patch("custom_components.enel_sp.EnelSpApiClient") as client_class,
    ):
        client_class.return_value = mock_api_client
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state == ConfigEntryState.LOADED
    create_session.assert_called_once_with(hass)
    assert client_class.call_args.kwargs["session"] is session


async def test_unload_entry_succeeds(hass, setup_integration):
    assert await hass.config_entries.async_unload(setup_integration.entry_id)
    assert setup_integration.state == ConfigEntryState.NOT_LOADED


async def test_unload_entry_makes_entities_unavailable(hass, setup_integration):
    await hass.config_entries.async_unload(setup_integration.entry_id)
    await hass.async_block_till_done()
    for state in hass.states.async_all("sensor"):
        assert state.state == "unavailable"


async def test_reload_entry_restores_loaded_state(
    hass, setup_integration, mock_api_client
):
    await hass.config_entries.async_reload(setup_integration.entry_id)
    await hass.async_block_till_done()
    assert setup_integration.state == ConfigEntryState.LOADED


async def test_async_reload_entry_calls_reload(
    hass, setup_integration, mock_api_client
):
    await async_reload_entry(hass, setup_integration)
    await hass.async_block_till_done()
    assert setup_integration.state == ConfigEntryState.LOADED


async def test_runtime_data_populated(hass, setup_integration):
    assert setup_integration.runtime_data.client is not None
    assert setup_integration.runtime_data.coordinator is not None
    assert setup_integration.runtime_data.integration is not None
    assert setup_integration.runtime_data.tariff_coordinator.data is not None


async def test_setup_entry_survives_the_aneel_being_down(
    recorder_mock, hass, mock_api_client, mock_aneel_client, enable_custom_integrations
):
    mock_aneel_client.async_get_catalog.side_effect = EnelSpApiClientError("down")
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"username": "user", "password": "pass"},
        unique_id="user",
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state == ConfigEntryState.LOADED
    assert entry.runtime_data.tariff_coordinator.data is None


async def test_scan_interval_defaults_to_const(hass, setup_integration):
    assert setup_integration.runtime_data.coordinator.update_interval == timedelta(
        seconds=DEFAULT_SCAN_INTERVAL_SECONDS
    )


async def test_scan_interval_picks_up_options(
    recorder_mock, hass, mock_api_client, enable_custom_integrations
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"username": "user", "password": "pass"},
        options={CONF_SCAN_INTERVAL: 600},
        unique_id="user",
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.coordinator.update_interval == timedelta(seconds=600)


async def test_remove_device_refuses_an_installation_the_portal_lists(
    hass, setup_integration
):
    device = dr.async_get(hass).async_get_device(
        identifiers={(DOMAIN, f"{setup_integration.entry_id}_0123456789")}
    )
    assert device is not None
    assert not await async_remove_config_entry_device(hass, setup_integration, device)


async def test_remove_device_allows_an_installation_the_portal_dropped(
    hass, setup_integration
):
    stale = dr.async_get(hass).async_get_or_create(
        config_entry_id=setup_integration.entry_id,
        identifiers={(DOMAIN, f"{setup_integration.entry_id}_0100000001")},
    )
    assert await async_remove_config_entry_device(hass, setup_integration, stale)


async def test_remove_device_allows_anything_before_the_first_refresh(
    hass, setup_integration
):
    setup_integration.runtime_data.coordinator.data = None
    device = dr.async_get(hass).async_get_device(
        identifiers={(DOMAIN, f"{setup_integration.entry_id}_0123456789")}
    )
    assert device is not None
    assert await async_remove_config_entry_device(hass, setup_integration, device)


async def test_setup_entry_saves_the_portal_data(hass, hass_storage, setup_integration):
    assert f"{DOMAIN}.{setup_integration.entry_id}" in hass_storage


async def test_setup_entry_starts_from_the_saved_data_while_the_portal_is_down(
    recorder_mock,
    hass,
    mock_api_client,
    sample_payload,
    enable_custom_integrations,
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"username": "user", "password": "pass"},
        unique_id="user",
    )
    entry.add_to_hass(hass)
    await EnelSpSnapshotStore(hass, entry.entry_id).async_save(sample_payload)
    mock_api_client.async_get_account.side_effect = EnelSpApiClientError("down")
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state == ConfigEntryState.LOADED
    assert entry.runtime_data.coordinator.data == sample_payload
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(hass.states.async_all("sensor")) == 10
    mock_api_client.async_get_account.assert_awaited()


async def test_setup_entry_without_saved_data_retries_while_the_portal_is_down(
    recorder_mock, hass, mock_api_client, enable_custom_integrations
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"username": "user", "password": "pass"},
        unique_id="user",
    )
    entry.add_to_hass(hass)
    mock_api_client.async_get_account.side_effect = EnelSpApiClientError("down")
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state == ConfigEntryState.SETUP_RETRY


async def test_remove_entry_deletes_the_saved_data(
    hass, hass_storage, setup_integration
):
    await EnelSpTokenStore(hass, setup_integration.entry_id).async_save(
        EnelSpTokens(refresh_token="refresh-1")
    )
    await hass.config_entries.async_remove(setup_integration.entry_id)
    await hass.async_block_till_done()
    assert f"{DOMAIN}.{setup_integration.entry_id}" not in hass_storage
    assert f"{DOMAIN}.{setup_integration.entry_id}.tokens" not in hass_storage


async def test_setup_entry_resumes_the_saved_session(
    recorder_mock, hass, mock_api_client, enable_custom_integrations
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"username": "user", "password": "pass"},
        unique_id="user",
    )
    entry.add_to_hass(hass)
    saved = EnelSpTokens(enel_id="e", refresh_token="refresh-1")
    store = EnelSpTokenStore(hass, entry.entry_id)
    await store.async_save(saved)
    with patch("custom_components.enel_sp.EnelSpApiClient") as client_class:
        client_class.return_value = mock_api_client
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    kwargs = client_class.call_args.kwargs
    assert kwargs["tokens"] == saved
    rotated = EnelSpTokens(enel_id="e", refresh_token="refresh-2")
    await kwargs["on_tokens_changed"](rotated)
    assert await store.async_load() == rotated
