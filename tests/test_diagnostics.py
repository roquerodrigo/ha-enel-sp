import json

from custom_components.enel_sp.api import EnelSpApiClientError
from custom_components.enel_sp.diagnostics import async_get_config_entry_diagnostics

from .conftest import ACCOUNT, CREDENTIALS


async def test_diagnostics_describe_the_entry(hass, setup_integration):
    diagnostics = await async_get_config_entry_diagnostics(hass, setup_integration)
    assert diagnostics["entry"] == {
        "version": 1,
        "domain": "enel_sp",
        "data": {"username": "**REDACTED**", "password": "**REDACTED**"},
        "options": {},
    }


async def test_diagnostics_describe_the_portal_data(hass, setup_integration):
    diagnostics = await async_get_config_entry_diagnostics(hass, setup_integration)
    data = diagnostics["coordinator_data"]
    assert data["account"]["tariff_flag"] == "yellow"
    assert data["fetched_at"] is not None
    [installation] = data["installations"]
    latest = installation["bills"][-1]
    assert latest["amount"] == 290.70
    assert latest["due_date"] == "2026-08-10"
    assert installation["compositions"][0]["taxes"] == 64.25


async def test_diagnostics_include_the_tariff_catalog(hass, setup_integration):
    diagnostics = await async_get_config_entry_diagnostics(hass, setup_integration)
    tariffs = diagnostics["tariff_data"]["tariffs"]
    assert tariffs[0]["subclass"] == "Baixa Renda"
    assert tariffs[0]["valid_from"] == "2026-07-04"


async def test_diagnostics_hold_nothing_that_identifies_the_customer(
    hass, setup_integration
):
    diagnostics = await async_get_config_entry_diagnostics(hass, setup_integration)
    dump = json.dumps(diagnostics, ensure_ascii=False)
    identifiers = {*CREDENTIALS.values(), ACCOUNT.enel_id, ACCOUNT.name}
    for installation in ACCOUNT.installations:
        identifiers |= {
            installation.number,
            installation.nickname,
            installation.address,
            installation.partner,
            installation.contract,
            installation.contract_account,
            installation.meter_serial,
            installation.move_in,
        }
    assert not [value for value in identifiers if f'"{value}"' in dump]
    assert ACCOUNT.installations[0].number not in dump


async def test_diagnostics_of_an_entry_that_failed_to_load(
    recorder_mock, hass, config_entry, mock_api_client
):
    mock_api_client.async_get_account.side_effect = EnelSpApiClientError("down")
    await hass.config_entries.async_setup(config_entry.entry_id)
    diagnostics = await async_get_config_entry_diagnostics(hass, config_entry)
    assert diagnostics["coordinator_data"] is None
    assert diagnostics["tariff_data"] is None


async def test_diagnostics_without_the_aneel_tariffs(hass, setup_integration):
    setup_integration.runtime_data.tariff_coordinator.data = None
    diagnostics = await async_get_config_entry_diagnostics(hass, setup_integration)
    assert diagnostics["tariff_data"] is None
    assert diagnostics["coordinator_data"] is not None
