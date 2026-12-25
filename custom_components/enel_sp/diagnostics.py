"""Diagnósticos do enel_sp."""

import json
from dataclasses import asdict
from typing import TYPE_CHECKING, cast

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .models import (
        EnelSpAccount,
        EnelSpConfigEntry,
        EnelSpDiagnosticsPayload,
        EnelSpInstallationData,
        EnelSpTariffCatalog,
        JsonValue,
    )

# O número identifica a unidade consumidora, e as datas, quem morou nela.
TO_REDACT: frozenset[str] = frozenset(
    {
        CONF_PASSWORD,
        CONF_USERNAME,
        "number",
        "move_in",
        "move_out",
        "enel_id",
        "name",
        "address",
        "partner",
        "contract",
        "contract_account",
        "meter_serial",
        "nickname",
    }
)


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,  # noqa: ARG001 -- parte da assinatura que o Home Assistant chama
    entry: EnelSpConfigEntry,
) -> EnelSpDiagnosticsPayload:
    """
    Retorna os diagnósticos sem o título da entry, que é o login.

    Eles também são pedidos quando o setup falhou, e o runtime_data só existe numa
    entry carregada.
    """
    diagnostics: EnelSpDiagnosticsPayload = {
        "entry": {
            "version": entry.version,
            "domain": entry.domain,
            "data": async_redact_data(entry.data, TO_REDACT),
            "options": async_redact_data(entry.options, TO_REDACT),
        },
        "coordinator_data": None,
        "tariff_data": None,
    }
    if entry.state is not ConfigEntryState.LOADED:
        return diagnostics
    payload = entry.runtime_data.coordinator.data
    diagnostics["coordinator_data"] = {
        "account": _describe(payload.account),
        # As instalações são indexadas pelo número, e a redação só apaga valores.
        "installations": [_describe(data) for data in payload.installations.values()],
        "fetched_at": payload.fetched_at.isoformat() if payload.fetched_at else None,
    }
    catalog: EnelSpTariffCatalog | None = entry.runtime_data.tariff_coordinator.data
    if catalog is not None:
        diagnostics["tariff_data"] = _describe(catalog)
    return diagnostics


def _describe(
    model: EnelSpAccount | EnelSpInstallationData | EnelSpTariffCatalog,
) -> dict[str, JsonValue]:
    """Transforma um modelo em JSON, com as datas em texto e sem dados pessoais."""
    serializable = json.loads(json.dumps(asdict(model), default=str))
    return cast("dict[str, JsonValue]", async_redact_data(serializable, TO_REDACT))
