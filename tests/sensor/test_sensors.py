from dataclasses import replace
from datetime import date
from unittest.mock import MagicMock

import pytest
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.enel_sp.api import EnelSpApiClientError
from custom_components.enel_sp.api.parsers import parse_account
from custom_components.enel_sp.const import DOMAIN
from custom_components.enel_sp.models import (
    EnelSpInstallationData,
    EnelSpPayload,
    EnelSpTariffFlag,
)
from custom_components.enel_sp.sensor.bill_amount_sensor import EnelSpBillAmountSensor
from custom_components.enel_sp.sensor.bill_consumption_sensor import (
    EnelSpBillConsumptionSensor,
)
from custom_components.enel_sp.sensor.bill_due_date_sensor import (
    EnelSpBillDueDateSensor,
)
from custom_components.enel_sp.sensor.bill_status_sensor import EnelSpBillStatusSensor
from custom_components.enel_sp.sensor.bills_processing_date_sensor import (
    EnelSpBillsProcessingDateSensor,
)
from custom_components.enel_sp.sensor.energy_price_sensor import EnelSpEnergyPriceSensor
from custom_components.enel_sp.sensor.last_portal_query_sensor import (
    EnelSpLastPortalQuerySensor,
)
from custom_components.enel_sp.sensor.meter_reading_sensor import (
    EnelSpMeterReadingSensor,
)
from custom_components.enel_sp.sensor.open_bills_amount_sensor import (
    EnelSpOpenBillsAmountSensor,
)
from custom_components.enel_sp.sensor.open_bills_count_sensor import (
    EnelSpOpenBillsCountSensor,
)
from custom_components.enel_sp.sensor.tariff_flag_sensor import EnelSpTariffFlagSensor

from ..conftest import (
    ACCOUNT,
    ACTIVE_INSTALLATION,
    AUGUST_PIS_COFINS_RATE,
    BILLS,
    CATALOG,
    INACTIVE_INSTALLATION,
    SEPTEMBER_BANDEIRA_TARIFARIA,
)

SENSORS_PER_INSTALLATION = 11


def _coordinator(payload, catalog=CATALOG):
    coordinator = MagicMock()
    coordinator.config_entry.entry_id = "eid"
    coordinator.config_entry.runtime_data.tariff_coordinator.data = catalog
    coordinator.data = payload

    return coordinator


def _expected_price(bandeira_tarifaria_rate: float) -> float:
    return (0.78938 + bandeira_tarifaria_rate) / (0.82 * (1 - AUGUST_PIS_COFINS_RATE))


def _state_by_unique_id(hass, entry, suffix: str):
    entity_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_{suffix}"
    )
    assert entity_id is not None
    state = hass.states.get(entity_id)
    assert state is not None

    return state


async def test_every_active_installation_gets_its_sensors(hass, setup_integration):
    assert len(hass.states.async_all("sensor")) == SENSORS_PER_INSTALLATION


async def test_bill_amount_state(hass, setup_integration):
    state = _state_by_unique_id(hass, setup_integration, "0123456789_bill_amount")

    assert state.state == "290.7"
    assert state.attributes["unit_of_measurement"] == "BRL"
    assert state.attributes["device_class"] == "monetary"
    assert state.attributes["state_class"] == "total"
    assert (
        state.attributes["last_reset"]
        == dt_util.start_of_local_day(date(2026, 8, 1)).isoformat()
    )
    assert state.attributes["installation_number"] == "0123456789"
    assert state.attributes["bill_month"] == 8
    assert state.attributes["taxes"] == 25.32


async def test_bill_consumption_state(hass, setup_integration):
    state = _state_by_unique_id(hass, setup_integration, "0123456789_bill_consumption")

    assert state.state == "300"
    assert state.attributes["unit_of_measurement"] == "kWh"
    assert state.attributes["device_class"] == "energy"
    assert state.attributes["daily_average"] == 10.0


async def test_bill_due_date_state(hass, setup_integration):
    state = _state_by_unique_id(hass, setup_integration, "0123456789_bill_due_date")
    midnight = dt_util.start_of_local_day(date(2026, 8, 10))

    assert state.state == dt_util.as_utc(midnight).isoformat()
    assert state.attributes["device_class"] == "timestamp"


async def test_bill_status_and_flag_states(hass, setup_integration):
    status = _state_by_unique_id(hass, setup_integration, "0123456789_bill_status")

    assert status.state == "paid"
    assert status.attributes["portal_status"] == "Paga"
    assert status.attributes["options"] == ["paid", "open", "overdue"]

    flag = _state_by_unique_id(hass, setup_integration, "0123456789_tariff_flag")

    assert flag.state == "yellow"


async def test_a_wording_the_integration_does_not_know_is_unknown(
    hass, setup_integration, mock_api_client
):
    account = parse_account("id", {"E_BANDEIRA": "AZUL"})
    mock_api_client.async_get_account.return_value = replace(
        ACCOUNT, tariff_flag=account.tariff_flag
    )
    mock_api_client.async_get_bills.return_value = (
        replace(BILLS[-1], status_text="Negociada"),
    )
    await setup_integration.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    status = _state_by_unique_id(hass, setup_integration, "0123456789_bill_status")

    assert status.state == "unknown"
    assert status.attributes["portal_status"] == "Negociada"

    flag = _state_by_unique_id(hass, setup_integration, "0123456789_tariff_flag")

    assert flag.state == "unknown"


async def test_last_portal_query_state(hass, setup_integration):
    state = _state_by_unique_id(hass, setup_integration, "0123456789_last_portal_query")

    assert dt_util.parse_datetime(state.state) is not None
    assert state.attributes["device_class"] == "timestamp"

    entry = er.async_get(hass).async_get(state.entity_id)

    assert entry is not None
    assert entry.entity_category == "diagnostic"


def test_last_portal_query_reports_when_the_portal_answered(sample_payload):
    sensor = EnelSpLastPortalQuerySensor(
        _coordinator(sample_payload), ACTIVE_INSTALLATION
    )

    assert sensor.native_value == sample_payload.fetched_at


async def test_bills_processing_date_state(hass, setup_integration):
    state = _state_by_unique_id(
        hass, setup_integration, "0123456789_bills_processing_date"
    )
    entry = er.async_get(hass).async_get(state.entity_id)

    midnight = dt_util.start_of_local_day(date(2026, 9, 1))

    assert state.state == dt_util.as_utc(midnight).isoformat()
    assert state.attributes["device_class"] == "timestamp"
    assert entry.entity_category == "diagnostic"


def test_bills_processing_date_sensor_without_bill():
    payload = EnelSpPayload(account=ACCOUNT, installations={})

    sensor = EnelSpBillsProcessingDateSensor(_coordinator(payload), ACTIVE_INSTALLATION)

    assert sensor.native_value is None


def test_bills_processing_date_sensor_without_a_date():
    data = EnelSpInstallationData(
        installation=ACTIVE_INSTALLATION, bills=(replace(BILLS[-1], processed_on=None),)
    )
    payload = EnelSpPayload(
        account=ACCOUNT, installations={ACTIVE_INSTALLATION.number: data}
    )

    sensor = EnelSpBillsProcessingDateSensor(_coordinator(payload), ACTIVE_INSTALLATION)

    assert sensor.native_value is None


async def test_devices_are_named_after_the_installation(hass, setup_integration):
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, f"{setup_integration.entry_id}_0123456789"), setup_integration.entry_id
    )

    assert device is not None
    assert device.name == "Casa"


async def test_installations_listed_later_are_added(hass, setup_integration):
    coordinator = setup_integration.runtime_data.coordinator
    payload: EnelSpPayload = coordinator.data
    coordinator.async_set_updated_data(
        EnelSpPayload(
            account=payload.account,
            installations={
                **payload.installations,
                INACTIVE_INSTALLATION.number: EnelSpInstallationData(
                    installation=INACTIVE_INSTALLATION, bills=BILLS[:1]
                ),
            },
        )
    )
    await hass.async_block_till_done()

    assert len(hass.states.async_all("sensor")) == 2 * SENSORS_PER_INSTALLATION

    state = _state_by_unique_id(hass, setup_integration, "0100000001_bill_amount")

    assert state.state == "350.1"


async def test_installations_dropped_by_the_portal_become_unavailable(
    hass, setup_integration
):
    coordinator = setup_integration.runtime_data.coordinator
    payload: EnelSpPayload = coordinator.data
    coordinator.async_set_updated_data(
        EnelSpPayload(account=payload.account, installations={})
    )
    await hass.async_block_till_done()
    state = _state_by_unique_id(hass, setup_integration, "0123456789_bill_amount")

    assert state.state == "unavailable"


async def test_a_deleted_installation_gets_its_sensors_back_when_it_returns(
    hass, setup_integration
):
    coordinator = setup_integration.runtime_data.coordinator
    payload: EnelSpPayload = coordinator.data
    without_installations = EnelSpPayload(account=payload.account, installations={})
    coordinator.async_set_updated_data(without_installations)
    devices = dr.async_get(hass)
    [device] = dr.async_entries_for_config_entry(devices, setup_integration.entry_id)
    devices.async_remove_device(device.id)
    await hass.async_block_till_done()

    assert hass.states.async_all("sensor") == []

    coordinator.async_set_updated_data(without_installations)
    coordinator.async_set_updated_data(payload)
    await hass.async_block_till_done()

    assert len(hass.states.async_all("sensor")) == SENSORS_PER_INSTALLATION


async def test_an_installation_that_returns_keeps_its_sensors(
    hass, setup_integration, caplog
):
    coordinator = setup_integration.runtime_data.coordinator
    payload: EnelSpPayload = coordinator.data
    coordinator.async_set_updated_data(
        EnelSpPayload(account=payload.account, installations={})
    )
    coordinator.async_set_updated_data(payload)
    await hass.async_block_till_done()
    state = _state_by_unique_id(hass, setup_integration, "0123456789_bill_amount")

    assert state.state == "290.7"
    assert len(hass.states.async_all("sensor")) == SENSORS_PER_INSTALLATION
    assert "does not generate unique IDs" not in caplog.text


def test_bill_amount_sensor(sample_payload):
    sensor = EnelSpBillAmountSensor(_coordinator(sample_payload), ACTIVE_INSTALLATION)

    assert sensor.unique_id == "eid_0123456789_bill_amount"
    assert sensor.native_value == 290.70
    assert sensor.device_class is SensorDeviceClass.MONETARY
    assert sensor.state_class is SensorStateClass.TOTAL
    assert sensor.last_reset == dt_util.start_of_local_day(date(2026, 8, 1))
    assert sensor.extra_state_attributes["icms"] == 52.33


def test_bill_amount_sensor_without_bill():
    payload = EnelSpPayload(account=ACCOUNT, installations={})
    sensor = EnelSpBillAmountSensor(_coordinator(payload), ACTIVE_INSTALLATION)

    assert sensor.native_value is None
    assert sensor.last_reset is None
    assert "icms" not in sensor.extra_state_attributes


def test_bill_consumption_sensor(sample_payload):
    sensor = EnelSpBillConsumptionSensor(
        _coordinator(sample_payload), ACTIVE_INSTALLATION
    )

    assert sensor.unique_id == "eid_0123456789_bill_consumption"
    assert sensor.native_value == 300
    assert sensor.device_class is SensorDeviceClass.ENERGY
    assert sensor.last_reset == dt_util.start_of_local_day(date(2026, 8, 1))
    assert sensor.extra_state_attributes["days"] == 30


def test_bill_consumption_sensor_without_bill():
    payload = EnelSpPayload(account=ACCOUNT, installations={})
    sensor = EnelSpBillConsumptionSensor(_coordinator(payload), ACTIVE_INSTALLATION)

    assert sensor.native_value is None
    assert sensor.last_reset is None


def test_bill_due_date_sensor(sample_payload):
    sensor = EnelSpBillDueDateSensor(_coordinator(sample_payload), ACTIVE_INSTALLATION)

    assert sensor.unique_id == "eid_0123456789_bill_due_date"
    assert sensor.native_value == dt_util.start_of_local_day(date(2026, 8, 10))
    assert sensor.device_class is SensorDeviceClass.TIMESTAMP


def test_bill_due_date_sensor_without_bill():
    payload = EnelSpPayload(account=ACCOUNT, installations={})

    assert (
        EnelSpBillDueDateSensor(_coordinator(payload), ACTIVE_INSTALLATION).native_value
        is None
    )


def test_bill_status_sensor(sample_payload):
    sensor = EnelSpBillStatusSensor(_coordinator(sample_payload), ACTIVE_INSTALLATION)

    assert sensor.unique_id == "eid_0123456789_bill_status"
    assert sensor.native_value == "paid"
    assert sensor.device_class is SensorDeviceClass.ENUM
    assert sensor.extra_state_attributes["portal_status"] == "Paga"


def test_bill_status_sensor_without_bill():
    payload = EnelSpPayload(account=ACCOUNT, installations={})
    sensor = EnelSpBillStatusSensor(_coordinator(payload), ACTIVE_INSTALLATION)

    assert sensor.native_value is None
    assert "portal_status" not in sensor.extra_state_attributes


def test_meter_reading_sensor(sample_payload):
    sensor = EnelSpMeterReadingSensor(_coordinator(sample_payload), ACTIVE_INSTALLATION)

    assert sensor.unique_id == "eid_0123456789_meter_reading"
    assert sensor.native_value == 4600
    assert sensor.state_class is SensorStateClass.TOTAL_INCREASING


def test_meter_reading_sensor_without_bill():
    payload = EnelSpPayload(account=ACCOUNT, installations={})

    assert (
        EnelSpMeterReadingSensor(
            _coordinator(payload), ACTIVE_INSTALLATION
        ).native_value
        is None
    )


def test_open_bills_sensors_with_unpaid_bills():
    bills = (
        BILLS[0],
        replace(BILLS[1], status_text="Vencida"),
        replace(BILLS[2], status_text="Em aberto"),
    )
    payload = EnelSpPayload(
        account=ACCOUNT,
        installations={
            ACTIVE_INSTALLATION.number: EnelSpInstallationData(
                installation=ACTIVE_INSTALLATION, bills=bills
            )
        },
    )
    amount = EnelSpOpenBillsAmountSensor(_coordinator(payload), ACTIVE_INSTALLATION)
    count = EnelSpOpenBillsCountSensor(_coordinator(payload), ACTIVE_INSTALLATION)

    assert amount.unique_id == "eid_0123456789_open_bills_amount"
    assert amount.native_value == 711.50
    assert amount.device_class is SensorDeviceClass.MONETARY
    assert count.unique_id == "eid_0123456789_open_bills_count"
    assert count.native_value == 2


def test_open_bills_sensors_without_installation():
    payload = EnelSpPayload(account=ACCOUNT, installations={})
    amount = EnelSpOpenBillsAmountSensor(_coordinator(payload), ACTIVE_INSTALLATION)
    count = EnelSpOpenBillsCountSensor(_coordinator(payload), ACTIVE_INSTALLATION)

    assert amount.native_value is None
    assert count.native_value is None


def test_tariff_flag_sensor(sample_payload):
    sensor = EnelSpTariffFlagSensor(_coordinator(sample_payload), ACTIVE_INSTALLATION)

    assert sensor.unique_id == "eid_0123456789_tariff_flag"
    assert sensor.native_value == EnelSpTariffFlag.YELLOW.value
    assert sensor.options == [
        "green",
        "yellow",
        "red_level_1",
        "red_level_2",
    ]


async def test_energy_price_state(hass, setup_integration):
    state = _state_by_unique_id(hass, setup_integration, "0123456789_energy_price")

    assert float(state.state) == pytest.approx(
        _expected_price(SEPTEMBER_BANDEIRA_TARIFARIA.rate), abs=1e-5
    )
    assert state.attributes["unit_of_measurement"] == "BRL/kWh"
    assert state.attributes["state_class"] == "measurement"
    assert state.attributes["tariff_source"] == "aneel"
    assert state.attributes["tariff_class"] == "Residencial"
    assert state.attributes["bandeira_tarifaria"] == "Vermelha P1"
    assert state.attributes["icms_rate"] == 18.0
    assert state.attributes["other_items"] == 9.39


async def test_energy_price_follows_the_tariff_coordinator(hass, setup_integration):
    tariff_coordinator = setup_integration.runtime_data.tariff_coordinator
    tariff_coordinator.async_set_updated_data(
        replace(CATALOG, bandeira_tarifaria_surcharges=())
    )
    await hass.async_block_till_done()
    state = _state_by_unique_id(hass, setup_integration, "0123456789_energy_price")

    assert float(state.state) == pytest.approx(_expected_price(0.0), abs=1e-5)
    assert "bandeira_tarifaria" not in state.attributes


def test_energy_price_sensor(sample_payload):
    sensor = EnelSpEnergyPriceSensor(_coordinator(sample_payload), ACTIVE_INSTALLATION)

    assert sensor.unique_id == "eid_0123456789_energy_price"

    attributes = sensor.extra_state_attributes

    assert attributes["tusd"] == 0.47242
    assert attributes["te"] == 0.31696
    assert attributes["tariff"] == 0.78938
    assert attributes["tariff_subgroup"] == "B1"
    assert attributes["tariff_subclass"] == "Residencial"
    assert attributes["tariff_valid_from"] == "2026-07-04"
    assert attributes["tariff_resolution"] == "RESOLUÇÃO HOMOLOGATÓRIA Nº 3.596"
    assert attributes["pis_cofins_rate"] == round(AUGUST_PIS_COFINS_RATE * 100, 4)
    assert attributes["tax_bill_year"] == 2026
    assert attributes["tax_bill_month"] == 8


def test_energy_price_sensor_without_the_catalog(sample_payload):
    sensor = EnelSpEnergyPriceSensor(
        _coordinator(sample_payload, catalog=None), ACTIVE_INSTALLATION
    )

    assert sensor.native_value == pytest.approx(
        (236.81 / 300) / (0.82 * (1 - AUGUST_PIS_COFINS_RATE)), abs=1e-5
    )

    attributes = sensor.extra_state_attributes

    assert attributes["tariff_source"] == "bill"
    assert "tusd" not in attributes
    assert "bandeira_tarifaria" not in attributes


def test_energy_price_sensor_without_a_bill_composition():
    payload = EnelSpPayload(
        account=ACCOUNT,
        installations={
            ACTIVE_INSTALLATION.number: EnelSpInstallationData(
                installation=ACTIVE_INSTALLATION, bills=BILLS
            )
        },
    )
    sensor = EnelSpEnergyPriceSensor(_coordinator(payload), ACTIVE_INSTALLATION)

    assert sensor.native_value is None
    assert "tariff_source" not in sensor.extra_state_attributes


def test_energy_price_sensor_without_installation():
    payload = EnelSpPayload(account=ACCOUNT, installations={})
    sensor = EnelSpEnergyPriceSensor(_coordinator(payload), ACTIVE_INSTALLATION)

    assert sensor.native_value is None


async def test_a_missing_reading_is_unknown_and_never_zero(
    hass, setup_integration, mock_api_client
):
    mock_api_client.async_get_bills.return_value = (
        *BILLS[:2],
        replace(
            BILLS[2],
            meter_reading=None,
            consumption=None,
            amount=None,
            days=None,
            status_text="Em aberto",
        ),
    )
    await setup_integration.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    for key in (
        "meter_reading",
        "bill_consumption",
        "bill_amount",
        "open_bills_amount",
    ):
        state = _state_by_unique_id(hass, setup_integration, f"0123456789_{key}")
        assert state.state == "unknown", key

    consumption = _state_by_unique_id(
        hass, setup_integration, "0123456789_bill_consumption"
    )

    assert consumption.attributes["days"] is None


async def test_the_price_follows_the_month_even_while_the_portal_is_down(
    hass, setup_integration, mock_api_client, mock_aneel_client, freezer
):
    october = replace(
        SEPTEMBER_BANDEIRA_TARIFARIA, month=date(2027, 10, 1), name="Verde", rate=0.0
    )
    mock_aneel_client.async_get_catalog.return_value = replace(
        CATALOG,
        bandeira_tarifaria_surcharges=(october, SEPTEMBER_BANDEIRA_TARIFARIA),
    )
    freezer.move_to("2027-09-30 23:00:00-07:00")
    runtime_data = setup_integration.runtime_data
    await runtime_data.tariff_coordinator.async_refresh()
    await runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done(wait_background_tasks=True)
    state = _state_by_unique_id(hass, setup_integration, "0123456789_energy_price")

    assert state.attributes["bandeira_tarifaria"] == "Vermelha P1"

    mock_api_client.async_get_account.side_effect = EnelSpApiClientError("down")
    freezer.move_to("2027-10-01 00:30:00-07:00")
    await runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    state = _state_by_unique_id(hass, setup_integration, "0123456789_energy_price")

    assert state.attributes["bandeira_tarifaria"] == "Verde"


async def test_unloading_removes_every_listener(hass, setup_integration):
    runtime_data = setup_integration.runtime_data

    assert runtime_data.coordinator._listeners
    assert runtime_data.tariff_coordinator._listeners
    assert await hass.config_entries.async_unload(setup_integration.entry_id)
    assert not runtime_data.coordinator._listeners
    assert not runtime_data.tariff_coordinator._listeners
