import asyncio
import logging
from dataclasses import replace
from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import UpdateFailed
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry

from custom_components.enel_sp.api import (
    EnelSpApiClientAuthenticationError,
    EnelSpApiClientError,
)
from custom_components.enel_sp.const import DOMAIN, FAILURE_GRACE_PERIOD
from custom_components.enel_sp.coordinators import (
    EnelSpPortalCoordinator,
)

from ..conftest import ACCOUNT, ACTIVE_INSTALLATION, BILLS, COMPOSITIONS


@pytest.fixture(autouse=True)
def importer():
    with patch(
        "custom_components.enel_sp.coordinators.portal_coordinator.EnelSpStatisticsImporter"
    ) as importer_class:
        importer_class.return_value.async_import = AsyncMock()
        yield importer_class


def _make_coordinator(hass, scan_interval=timedelta(minutes=5)):
    client = AsyncMock()
    client.async_get_account = AsyncMock(return_value=ACCOUNT)
    client.async_get_bills = AsyncMock(return_value=BILLS)
    client.async_get_bill_compositions = AsyncMock(return_value=COMPOSITIONS)
    coord = EnelSpPortalCoordinator(
        hass=hass,
        config_entry=MockConfigEntry(domain=DOMAIN),
        client=client,
        snapshot_store=AsyncMock(),
        scan_interval=scan_interval,
    )
    return coord, client


def test_init_sets_domain_name(hass):
    coord, _ = _make_coordinator(hass)
    assert coord.name == DOMAIN


def test_init_sets_update_interval(hass):
    coord, _ = _make_coordinator(hass, scan_interval=timedelta(seconds=42))
    assert coord.update_interval == timedelta(seconds=42)


async def test_update_data_keys_active_installations_by_number(hass):
    coord, client = _make_coordinator(hass)
    payload = await coord._async_update_data()
    assert payload.account is ACCOUNT
    assert set(payload.installations) == {ACTIVE_INSTALLATION.number}
    assert payload.installations[ACTIVE_INSTALLATION.number].bills == BILLS
    client.async_get_bills.assert_awaited_once_with(ACTIVE_INSTALLATION)


async def test_update_data_records_when_the_portal_answered(hass, freezer):
    freezer.move_to("2026-09-01 12:30:00+00:00")
    coord, _ = _make_coordinator(hass)
    payload = await coord._async_update_data()
    assert payload.fetched_at == dt_util.utcnow()


async def test_last_known_data_keeps_when_the_portal_answered(hass, sample_payload):
    coord, client = _make_coordinator(hass)
    coord.data = sample_payload
    client.async_get_account.side_effect = EnelSpApiClientError("blip")
    payload = await coord._async_update_data()
    assert payload.fetched_at == sample_payload.fetched_at


async def test_update_data_imports_the_history(hass, importer, sample_payload):
    coord, _ = _make_coordinator(hass)
    payload = await coord._async_update_data()
    importer.assert_called_once_with(hass)
    importer.return_value.async_import.assert_awaited_once_with(
        payload.installations, {}
    )
    coord.data = sample_payload
    payload = await coord._async_update_data()
    importer.return_value.async_import.assert_awaited_with(
        payload.installations, sample_payload.installations
    )


async def test_update_data_skips_the_history_import_on_failure(
    hass, sample_payload, importer
):
    coord, client = _make_coordinator(hass)
    coord.data = sample_payload
    client.async_get_account.side_effect = EnelSpApiClientError("blip")
    await coord._async_update_data()
    importer.assert_not_called()


async def test_update_data_raises_update_failed_on_api_error(hass):
    coord, client = _make_coordinator(hass)
    client.async_get_account.side_effect = EnelSpApiClientError("down")
    with pytest.raises(UpdateFailed) as error:
        await coord._async_update_data()
    assert error.value.translation_domain == DOMAIN
    assert error.value.translation_key == "update_failed"
    assert error.value.translation_placeholders == {"error": "down"}


async def test_update_data_raises_update_failed_when_bills_fail(hass):
    coord, client = _make_coordinator(hass)
    client.async_get_bills.side_effect = EnelSpApiClientError("down")
    with pytest.raises(UpdateFailed):
        await coord._async_update_data()


async def test_update_data_raises_auth_failed_on_auth_error(hass):
    coord, client = _make_coordinator(hass)
    client.async_get_account.side_effect = EnelSpApiClientAuthenticationError("no")
    with pytest.raises(ConfigEntryAuthFailed) as error:
        await coord._async_update_data()
    assert error.value.translation_domain == DOMAIN
    assert error.value.translation_key == "invalid_auth"


def test_an_outage_shorter_than_a_day_is_absorbed():
    assert timedelta(days=1) == FAILURE_GRACE_PERIOD


async def test_update_data_serves_last_known_data_within_grace_period(
    hass, sample_payload
):
    coord, client = _make_coordinator(hass)
    coord.data = sample_payload
    client.async_get_account.side_effect = EnelSpApiClientError("blip")
    assert await coord._async_update_data() is sample_payload


async def test_update_data_raises_update_failed_after_grace_period(
    hass, sample_payload
):
    coord, client = _make_coordinator(hass)
    coord.data = sample_payload
    client.async_get_account.side_effect = EnelSpApiClientError("down")
    coord._first_failure_at = (
        dt_util.utcnow() - FAILURE_GRACE_PERIOD - timedelta(seconds=1)
    )
    with pytest.raises(UpdateFailed):
        await coord._async_update_data()


async def test_update_data_clears_failure_window_after_success(hass):
    coord, _ = _make_coordinator(hass)
    coord._first_failure_at = dt_util.utcnow()
    await coord._async_update_data()
    assert coord._first_failure_at is None


async def test_auth_error_is_not_absorbed_by_the_grace_period(hass, sample_payload):
    coord, client = _make_coordinator(hass)
    coord.data = sample_payload
    client.async_get_account.side_effect = EnelSpApiClientAuthenticationError("no")
    with pytest.raises(ConfigEntryAuthFailed):
        await coord._async_update_data()


async def test_update_data_keeps_the_bill_compositions(hass):
    coord, client = _make_coordinator(hass)
    payload = await coord._async_update_data()
    data = payload.installations[ACTIVE_INSTALLATION.number]
    assert data.compositions == COMPOSITIONS
    client.async_get_bill_compositions.assert_awaited_once_with(ACTIVE_INSTALLATION)


@pytest.mark.parametrize(
    "error",
    [EnelSpApiClientError("down"), EnelSpApiClientAuthenticationError("no")],
)
async def test_composition_failure_keeps_the_last_known_compositions(
    hass, sample_payload, error
):
    coord, client = _make_coordinator(hass)
    coord.data = sample_payload
    client.async_get_bill_compositions.side_effect = error
    payload = await coord._async_update_data()
    data = payload.installations[ACTIVE_INSTALLATION.number]
    assert data.bills == BILLS
    assert data.compositions == COMPOSITIONS


async def test_composition_failure_without_history_yields_no_compositions(hass):
    coord, client = _make_coordinator(hass)
    client.async_get_bill_compositions.side_effect = EnelSpApiClientError("down")
    payload = await coord._async_update_data()
    assert payload.installations[ACTIVE_INSTALLATION.number].compositions == ()


async def test_update_data_saves_the_payload(hass):
    coord, _ = _make_coordinator(hass)
    payload = await coord._async_update_data()
    snapshot_store = coord._snapshot_store
    snapshot_store.async_save.assert_awaited_once_with(payload)


async def test_update_data_does_not_save_the_last_known_payload(hass, sample_payload):
    coord, client = _make_coordinator(hass)
    coord.data = sample_payload
    client.async_get_account.side_effect = EnelSpApiClientError("blip")
    await coord._async_update_data()
    coord._snapshot_store.async_save.assert_not_awaited()


async def test_update_data_fetches_bills_and_compositions_concurrently(hass):
    coord, client = _make_coordinator(hass)
    both_started = asyncio.Event()
    started: list[str] = []

    def _waiting_for_the_other(name, result):
        async def _call(_installation):
            started.append(name)
            if len(started) == 2:
                both_started.set()
            await asyncio.wait_for(both_started.wait(), timeout=1)
            return result

        return _call

    client.async_get_bills.side_effect = _waiting_for_the_other("bills", BILLS)
    client.async_get_bill_compositions.side_effect = _waiting_for_the_other(
        "compositions", COMPOSITIONS
    )
    payload = await coord._async_update_data()
    assert sorted(started) == ["bills", "compositions"]
    assert payload.installations[ACTIVE_INSTALLATION.number].bills == BILLS


SECOND_INSTALLATION = replace(
    ACTIVE_INSTALLATION, number="0123456780", nickname="Praia"
)


def _bills_failing_for(number: str, error: Exception):
    async def _bills(installation):
        if installation.number == number:
            raise error
        return BILLS

    return _bills


@pytest.fixture
def two_installations(mock_api_client):
    mock_api_client.async_get_account.return_value = replace(
        ACCOUNT, installations=(ACTIVE_INSTALLATION, SECOND_INSTALLATION)
    )
    return mock_api_client


async def test_a_failing_installation_spares_the_others(
    hass, two_installations, setup_integration, freezer
):
    coord = setup_integration.runtime_data.coordinator
    fetched_at = coord.data.fetched_at
    two_installations.async_get_bills.side_effect = _bills_failing_for(
        SECOND_INSTALLATION.number, EnelSpApiClientError("down")
    )
    freezer.tick(timedelta(hours=1))
    await coord.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.praia_bill_amount").state == "290.7"
    outdated = hass.states.get("sensor.praia_last_portal_query").state
    assert outdated == fetched_at.isoformat(timespec="seconds")
    assert hass.states.get("sensor.casa_last_portal_query").state > outdated

    freezer.tick(FAILURE_GRACE_PERIOD)
    await coord.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.praia_bill_amount").state == "unavailable"
    assert hass.states.get("sensor.casa_bill_amount").state == "290.7"

    two_installations.async_get_bills.side_effect = None
    await coord.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.praia_bill_amount").state == "290.7"


async def test_a_recovered_installation_gets_a_new_grace_period(
    hass, two_installations, setup_integration, freezer
):
    coord = setup_integration.runtime_data.coordinator
    failing = _bills_failing_for(
        SECOND_INSTALLATION.number, EnelSpApiClientError("down")
    )
    for side_effect in (failing, None, failing):
        two_installations.async_get_bills.side_effect = side_effect
        await coord.async_refresh()
        freezer.tick(FAILURE_GRACE_PERIOD / 2)
    await coord.async_refresh()
    assert SECOND_INSTALLATION.number in coord.data.installations


async def test_a_failing_installation_does_not_block_the_first_setup(
    recorder_mock, hass, config_entry, two_installations
):
    two_installations.async_get_bills.side_effect = _bills_failing_for(
        SECOND_INSTALLATION.number, EnelSpApiClientError("down")
    )
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.casa_bill_amount").state == "290.7"
    assert hass.states.get("sensor.praia_bill_amount") is None


async def test_rejected_credentials_of_one_installation_start_the_reauth(hass):
    coord, client = _make_coordinator(hass)
    client.async_get_account.return_value = replace(
        ACCOUNT, installations=(ACTIVE_INSTALLATION, SECOND_INSTALLATION)
    )
    client.async_get_bills.side_effect = _bills_failing_for(
        SECOND_INSTALLATION.number, EnelSpApiClientAuthenticationError("no")
    )
    with pytest.raises(ConfigEntryAuthFailed):
        await coord._async_update_data()


async def test_a_failure_waits_for_the_other_calls(hass):
    coord, client = _make_coordinator(hass)
    finished = []

    async def _slow_compositions(_installation):
        await asyncio.sleep(0.01)
        finished.append(True)
        return COMPOSITIONS

    client.async_get_bills.side_effect = EnelSpApiClientError("down")
    client.async_get_bill_compositions.side_effect = _slow_compositions
    with pytest.raises(UpdateFailed):
        await coord._async_update_data()
    assert finished == [True]


async def test_the_poll_after_a_failure_recovers_without_a_reload(
    hass, setup_integration, mock_api_client
):
    coord = setup_integration.runtime_data.coordinator
    coord._first_failure_at = dt_util.utcnow() - FAILURE_GRACE_PERIOD
    mock_api_client.async_get_account.side_effect = EnelSpApiClientError("down")
    await coord.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.casa_bill_amount").state == "unavailable"
    mock_api_client.async_get_account.side_effect = None
    await coord.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.casa_bill_amount").state == "290.7"


@pytest.mark.parametrize("method", ["async_get_account", "async_get_bill_compositions"])
async def test_failures_never_log_what_diagnostics_redact(
    hass, setup_integration, mock_api_client, caplog, method
):
    caplog.clear()
    getattr(mock_api_client, method).side_effect = EnelSpApiClientError("down")
    await setup_integration.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    records = [record for record in caplog.records if record.name.endswith("enel_sp")]
    assert records
    assert ACTIVE_INSTALLATION.number not in "".join(
        record.getMessage() for record in records
    )
    assert max(record.levelno for record in records) == logging.DEBUG
