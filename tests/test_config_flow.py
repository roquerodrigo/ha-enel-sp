from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType

from custom_components.enel_sp.api import (
    EnelSpApiClientAuthenticationError,
    EnelSpApiClientCommunicationError,
    EnelSpApiClientError,
)
from custom_components.enel_sp.const import DOMAIN

from .conftest import ACCOUNT, CREDENTIALS, UNIQUE_ID

if TYPE_CHECKING:
    from collections.abc import Generator

NEW_CREDENTIALS = {**CREDENTIALS, "password": "new-test-password"}
OTHER_ACCOUNT = {"username": "jane@example.com", "password": "test-password"}
ERRORS = pytest.mark.parametrize(
    ("exception", "error"),
    [
        (EnelSpApiClientAuthenticationError("rejected"), "auth"),
        (EnelSpApiClientCommunicationError("offline"), "connection"),
        (EnelSpApiClientError("unexpected"), "unknown"),
    ],
)
UPDATES = pytest.mark.parametrize(
    ("start", "reason"),
    [
        ("start_reauth_flow", "reauth_successful"),
        ("start_reconfigure_flow", "reconfigure_successful"),
    ],
)


@pytest.fixture(autouse=True)
def log_in(recorder_mock, mock_api_client) -> Generator:
    """Substitui o login que valida as credenciais."""
    with patch("custom_components.enel_sp.config_flow.EnelSpApiClient") as client_class:
        login = AsyncMock(return_value=ACCOUNT)
        client_class.return_value.async_login = login
        yield login


async def _start_user_flow(hass):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )


async def _submit(hass, flow, user_input):
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], user_input)
    await hass.async_block_till_done(wait_background_tasks=True)
    return result


async def test_user_creates_the_entry(hass):
    flow = await _start_user_flow(hass)
    assert flow["type"] is FlowResultType.FORM
    result = await _submit(hass, flow, CREDENTIALS)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == CREDENTIALS["username"]
    assert result["data"] == CREDENTIALS
    assert result["result"].unique_id == UNIQUE_ID


@ERRORS
async def test_user_recovers_from_an_error(hass, log_in, exception, error):
    flow = await _start_user_flow(hass)
    log_in.side_effect = exception
    result = await _submit(hass, flow, CREDENTIALS)
    assert result["errors"] == {"base": error}
    log_in.side_effect = None
    result = await _submit(hass, flow, CREDENTIALS)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_aborts_on_a_configured_account(hass, config_entry):
    result = await _submit(hass, await _start_user_flow(hass), CREDENTIALS)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_validation_releases_its_session(hass):
    with patch(
        "custom_components.enel_sp.config_flow.async_create_clientsession"
    ) as create:
        await _submit(hass, await _start_user_flow(hass), CREDENTIALS)
    create.assert_called_once_with(hass, auto_cleanup=False)
    create.return_value.detach.assert_called_once_with()


async def test_validation_releases_its_session_after_a_failure(hass, log_in):
    log_in.side_effect = EnelSpApiClientCommunicationError("offline")
    with patch(
        "custom_components.enel_sp.config_flow.async_create_clientsession"
    ) as create:
        await _submit(hass, await _start_user_flow(hass), CREDENTIALS)
    create.return_value.detach.assert_called_once_with()


@UPDATES
async def test_new_credentials_reload_a_setup_integration_once(
    hass, setup_integration, mock_api_client, start, reason
):
    flow = await getattr(setup_integration, start)(hass)
    mock_api_client.async_get_account.reset_mock()
    result = await _submit(hass, flow, NEW_CREDENTIALS)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == reason
    assert setup_integration.data == NEW_CREDENTIALS
    assert setup_integration.state is ConfigEntryState.LOADED
    mock_api_client.async_get_account.assert_awaited_once()


@UPDATES
async def test_the_credentials_of_another_account_are_refused(
    hass, setup_integration, start, reason
):
    flow = await getattr(setup_integration, start)(hass)
    result = await _submit(hass, flow, OTHER_ACCOUNT)
    assert result["reason"] == "unique_id_mismatch"
    assert setup_integration.data == CREDENTIALS


@ERRORS
async def test_reauth_recovers_from_an_error(
    hass, setup_integration, log_in, exception, error
):
    flow = await setup_integration.start_reauth_flow(hass)
    log_in.side_effect = exception
    result = await _submit(hass, flow, NEW_CREDENTIALS)
    assert result["errors"] == {"base": error}
    log_in.side_effect = None
    result = await _submit(hass, flow, NEW_CREDENTIALS)
    assert result["reason"] == "reauth_successful"
