import asyncio
from dataclasses import replace
from datetime import timedelta
from unittest.mock import MagicMock, patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry

from custom_components.enel_sp.api import EnelSpApiClientError
from custom_components.enel_sp.const import DEFAULT_SCAN_INTERVAL_SECONDS, DOMAIN
from custom_components.enel_sp.models import EnelSpTokens
from custom_components.enel_sp.storage.snapshot_store import EnelSpSnapshotStore
from custom_components.enel_sp.storage.token_store import EnelSpTokenStore


async def test_setup_entry_loads_successfully(hass, setup_integration):
    assert setup_integration.state == ConfigEntryState.LOADED


async def test_setup_entry_creates_sensors_for_active_installations(
    hass, setup_integration
):
    assert len(hass.states.async_all("sensor")) == 10


async def test_setup_entry_gives_the_client_a_dedicated_session(
    recorder_mock, hass, config_entry, mock_api_client
):
    session = MagicMock()
    entry = config_entry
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


async def test_runtime_data_populated(hass, setup_integration):
    assert setup_integration.runtime_data.coordinator.data is not None
    assert setup_integration.runtime_data.tariff_coordinator.data is not None


async def test_setup_entry_survives_the_aneel_being_down(
    recorder_mock, hass, config_entry, mock_api_client, mock_aneel_client
):
    mock_aneel_client.async_get_catalog.side_effect = EnelSpApiClientError("down")
    entry = config_entry
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state == ConfigEntryState.LOADED
    assert entry.runtime_data.tariff_coordinator.data is None


async def test_scan_interval_defaults_to_const(hass, setup_integration):
    assert setup_integration.runtime_data.coordinator.update_interval == timedelta(
        seconds=DEFAULT_SCAN_INTERVAL_SECONDS
    )


async def test_scan_interval_picks_up_options(recorder_mock, hass, mock_api_client):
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


async def _remove_device(hass, hass_ws_client, entry, number: str) -> bool:
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, f"{entry.entry_id}_{number}")},
    )
    assert await async_setup_component(hass, "config", {})
    client = await hass_ws_client(hass)
    response = await client.remove_device(device.id)
    await hass.async_block_till_done()
    return response["success"]


async def test_remove_device_refuses_an_installation_the_portal_lists(
    hass, hass_ws_client, setup_integration
):
    assert not await _remove_device(
        hass, hass_ws_client, setup_integration, "0123456789"
    )


async def test_remove_device_allows_an_installation_the_portal_dropped(
    hass, hass_ws_client, setup_integration
):
    assert await _remove_device(hass, hass_ws_client, setup_integration, "0100000001")


async def test_remove_device_refuses_an_installation_that_is_failing(
    hass, hass_ws_client, setup_integration
):
    coordinator = setup_integration.runtime_data.coordinator
    coordinator.async_set_updated_data(replace(coordinator.data, installations={}))
    assert not await _remove_device(
        hass, hass_ws_client, setup_integration, "0123456789"
    )


async def test_remove_device_of_an_unloaded_entry(
    hass, hass_ws_client, setup_integration
):
    await hass.config_entries.async_unload(setup_integration.entry_id)
    assert await _remove_device(hass, hass_ws_client, setup_integration, "0100000001")


async def test_setup_entry_saves_the_portal_data(hass, hass_storage, setup_integration):
    assert f"{DOMAIN}.{setup_integration.entry_id}" in hass_storage


async def test_setup_entry_starts_from_the_saved_data_while_the_portal_is_down(
    recorder_mock,
    hass,
    config_entry,
    mock_api_client,
    sample_payload,
):
    entry = config_entry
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
    recorder_mock, hass, config_entry, mock_api_client
):
    entry = config_entry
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
    recorder_mock, hass, config_entry, mock_api_client
):
    entry = config_entry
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


async def test_unloading_stops_the_query_in_the_background(
    hass, setup_integration, mock_api_client
):
    asked = asyncio.Event()
    stopped = asyncio.Event()

    async def _never_answers():
        asked.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    mock_api_client.async_get_account.side_effect = _never_answers
    await hass.config_entries.async_reload(setup_integration.entry_id)
    await asked.wait()
    assert setup_integration.state is ConfigEntryState.LOADED
    assert await hass.config_entries.async_unload(setup_integration.entry_id)
    await hass.async_block_till_done()
    assert stopped.is_set()


async def test_a_failed_setup_releases_the_session(
    recorder_mock, hass, config_entry, mock_api_client
):
    mock_api_client.async_get_account.side_effect = EnelSpApiClientError("down")
    with patch(
        "custom_components.enel_sp.async_create_clientsession"
    ) as create_session:
        sessions = []
        create_session.side_effect = lambda hass: (
            sessions.append(async_create_clientsession(hass)) or sessions[-1]
        )
        await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY
    assert [session.closed for session in sessions] == [True]
