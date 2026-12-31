"""
Contrato com as instalações existentes.

Nada aqui pode mudar sem uma migração: são identificadores guardados nos registros
do Home Assistant, séries guardadas no recorder, arquivos guardados em ``.storage`` e
estados e atributos lidos por automações.
"""

import json
from copy import deepcopy
from datetime import UTC, datetime

import pytest
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    list_statistic_ids,
    statistics_during_period,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.recorder.common import (
    async_wait_recording_done,
)

ENTRY_ID = "01EXISTINGENTRY0000000000A"
DATA = {"username": "maria@example.com", "password": "test-password"}
OPTIONS = {"scan_interval": 1800.0}
NUMBER = "0123456789"
SERVICES_URL = "https://integration-latam-prod.enel.com"
ANEEL_URL = "https://dadosabertos.aneel.gov.br/api/3/action/datastore_search"
ENERGY_ID = f"enel_sp:{NUMBER}_energy"
COST_ID = f"enel_sp:{NUMBER}_cost"
SNAPSHOT_KEY = f"enel_sp.{ENTRY_ID}"
TOKENS_KEY = f"enel_sp.{ENTRY_ID}.tokens"
SENSORS = (
    "bill_amount",
    "bill_consumption",
    "bill_due_date",
    "bill_status",
    "bills_processing_date",
    "energy_price",
    "last_portal_query",
    "meter_reading",
    "open_bills_amount",
    "open_bills_count",
    "tariff_flag",
)

STORED_TOKENS = {
    "enel_id": "6f1a2b3c-0000-4000-8000-000000000000",
    "refresh_token": "stored-refresh-token",
    "services_token": "stored.services.token",
    "services_token_expires_at": 4_000_000_000,
}
STORED_INSTALLATION = {
    "number": NUMBER,
    "nickname": "Casa",
    "address": "R Exemplo, 100",
    "partner": "0012345678",
    "contract": "0098765432",
    "contract_account": "123456789012",
    "voltage_level": "BT",
    "meter_serial": "12345678",
    "move_in": "20250801",
    "move_out": "99991231",
}


def _stored_bill(month: int, amount: float, consumption: float, reading: float) -> dict:
    return {
        "year": 2026,
        "month": month,
        "amount": amount,
        "consumption": consumption,
        "days": 30,
        "daily_consumption": 10.0,
        "due_date": f"2026-{month:02}-10",
        "status_text": "Paga",
        "meter_reading": reading,
        "icms": 52.33,
        "icms_rate": 18.0,
        "energy_amount": 236.81,
        "taxes": 25.32,
        "interest": 0.68,
    }


STORED_SNAPSHOT = {
    "account": {
        "enel_id": STORED_TOKENS["enel_id"],
        "name": "Maria Silva",
        "tariff_flag": "yellow",
        "installations": [STORED_INSTALLATION],
    },
    "installations": [
        {
            "installation": STORED_INSTALLATION,
            "bills": [
                _stored_bill(6, 350.10, 350.0, 3900.0),
                _stored_bill(7, 420.80, 400.0, 4300.0),
                {**_stored_bill(8, 290.70, 300.0, 4600.0), "status_text": "Em aberto"},
            ],
            "compositions": [
                {
                    "year": 2026,
                    "month": 8,
                    "energy": 100.0,
                    "distribution": 80.0,
                    "transmission": 20.0,
                    "sector_charges": 16.47,
                    "losses": 10.0,
                    "taxes": 64.25,
                    "other_items": 9.39,
                }
            ],
        }
    ],
    "fetched_at": "2026-09-01T12:30:00+00:00",
}
TARIFF_RECORD = {
    "DscREH": "RESOLUÇÃO HOMOLOGATÓRIA Nº 3.596",
    "DatInicioVigencia": "2026-07-04",
    "DatFimVigencia": "2027-07-03",
    "DscSubGrupo": "B1",
    "DscClasse": "Residencial",
    "DscSubClasse": "Residencial",
    "VlrTUSD": "472,42",
    "VlrTE": "316,96",
}
BANDEIRA_TARIFARIA_RECORD = {
    "DatCompetencia": "2026-09-01",
    "NomBandeiraAcionada": "Vermelha P1",
    "VlrAdicionalBandeira": "44,63",
}


def _history_row(bill: dict) -> dict:
    """Desfaz a leitura de uma conta salva, para o portal repetir a mesma conta."""
    return {
        "BILLING_PERIOD": f"{bill['year']}/{bill['month']:02}",
        "VALOR_TOTAL": bill["amount"],
        "VALOR_CONSUMO": bill["consumption"],
        "VALOR_DIAS": bill["days"],
        "VALOR_CONSUMO_DIA": bill["daily_consumption"],
        "VENCIMENTO": bill["due_date"].replace("-", ""),
        "STATUS": bill["status_text"],
        "VALOR_LEIT_PER1": bill["meter_reading"],
        "VALOR_ICMS": "18",
        "VALOR_ICMS_FAT": bill["icms"],
        "VALOR_DIAS_FAT": bill["energy_amount"],
        "VALOR_IMPO": bill["taxes"],
        "VALOR_JUROS": bill["interest"],
        "DATA_PROC": "20260901",
    }


SERVICES = {
    "exp-portalsp-pro/api/getloginv2": {
        "E_NOME": "Maria",
        "E_SOBRENOME": "Silva",
        "E_BANDEIRA": "AMARELA",
        "ET_INST": [
            {
                "ANLAGE": NUMBER,
                "APELIDO": "Casa",
                "ENDERECO": "R Exemplo, 100",
                "PARTNER": "0012345678",
                "VERTRAG": "0098765432",
                "VKONT": "123456789012",
                "NIVEL_TENSAO": "BT",
                "SERIE": "000000000012345678",
                "EINZDAT": "20250801",
                "AUSZDAT": "99991231",
            }
        ],
    },
    "exp-portalsp-pro/api/portalinfo": {},
    "exp-portalsp-pro/api/usagehistory": {
        "ET_HISTORICO": [
            _history_row(bill) for bill in STORED_SNAPSHOT["installations"][0]["bills"]
        ]
    },
    "exp-portalweb-pro/api/validatecomposicaofatura": {
        "ET_COMPOSICAO": [
            {
                "BILLING_PERIOD": "08/2026",
                "ENERGIA": 100.0,
                "DISTRIBUICAO": 80.0,
                "TRANSMISSAO": 20.0,
                "ENCARGOS": 16.47,
                "PERDAS": 10.0,
                "TRIBUTOS": 64.25,
                "DEMAIS_ITENS": 9.39,
            }
        ]
    },
}


@pytest.fixture
def aneel(aioclient_mock):
    for resource_id, record in (
        ("fcf2906c-7c32-4b9b-a637-054e7a5234f4", TARIFF_RECORD),
        ("0591b8f6-fe54-437b-b72b-1aa2efd46e42", BANDEIRA_TARIFARIA_RECORD),
    ):
        aioclient_mock.get(
            f"{ANEEL_URL}?resource_id={resource_id}",
            json={"success": True, "result": {"records": [record]}},
        )


@pytest.fixture
def portal_answers(aioclient_mock):
    for path, body in SERVICES.items():
        aioclient_mock.post(
            f"{SERVICES_URL}/{path}", json={"Body": {"E_RESULT": "", **body}}
        )


@pytest.fixture
def portal_is_down(aioclient_mock):
    for path in SERVICES:
        aioclient_mock.post(f"{SERVICES_URL}/{path}", status=503)


@pytest.fixture
async def existing_entry(recorder_mock, hass, hass_storage, aneel) -> MockConfigEntry:
    """Entry de uma versão anterior, com o dispositivo renomeado pelo usuário."""
    await hass.config.async_set_time_zone("America/Sao_Paulo")
    for key, data in ((SNAPSHOT_KEY, STORED_SNAPSHOT), (TOKENS_KEY, STORED_TOKENS)):
        hass_storage[key] = {
            "version": 1,
            "minor_version": 1,
            "key": key,
            "data": deepcopy(data),
        }

    for statistic_id, name, unit_class, unit, rows in (
        (
            ENERGY_ID,
            "Casa Bill consumption",
            "energy",
            "kWh",
            [(6, 3900.0, 350.0), (7, 4300.0, 750.0)],
        ),
        (
            COST_ID,
            "Casa Bill amount",
            None,
            "BRL",
            [(6, 350.10, 350.10), (7, 420.80, 770.90)],
        ),
    ):
        async_add_external_statistics(
            hass,
            {
                "mean_type": StatisticMeanType.NONE,
                "has_sum": True,
                "name": name,
                "source": "enel_sp",
                "statistic_id": statistic_id,
                "unit_class": unit_class,
                "unit_of_measurement": unit,
            },
            [
                {
                    "start": datetime(2026, month, 1, 3, tzinfo=UTC),
                    "state": state,
                    "sum": total,
                }
                for month, state, total in rows
            ],
        )

    await async_wait_recording_done(hass)

    entry = MockConfigEntry(
        domain="enel_sp",
        entry_id=ENTRY_ID,
        title=DATA["username"],
        data=DATA,
        options=OPTIONS,
        unique_id="maria_example_com",
        version=1,
    )
    entry.add_to_hass(hass)
    devices = dr.async_get(hass)
    device = devices.async_get_or_create(
        config_entry_id=ENTRY_ID,
        identifiers={("enel_sp", f"{ENTRY_ID}_{NUMBER}")},
        name="Casa",
    )
    devices.async_update_device(device.id, name_by_user="Apartamento")
    for key in SENSORS:
        er.async_get(hass).async_get_or_create(
            "sensor",
            "enel_sp",
            f"{ENTRY_ID}_{NUMBER}_{key}",
            config_entry=entry,
            device_id=device.id,
            suggested_object_id=f"casa_{key}",
        )

    return entry


@pytest.fixture
async def offline_entry(hass, existing_entry, portal_is_down):
    """A entry existente carregada só com o que está salvo."""
    await hass.config_entries.async_setup(ENTRY_ID)
    await hass.async_block_till_done(wait_background_tasks=True)

    return existing_entry


@pytest.fixture
async def refreshed_entry(hass, existing_entry, portal_answers):
    """A entry existente depois da primeira consulta ao portal."""
    await hass.config_entries.async_setup(ENTRY_ID)
    await hass.async_block_till_done(wait_background_tasks=True)
    await async_wait_recording_done(hass)

    return existing_entry


async def test_the_entry_still_loads(offline_entry):
    assert offline_entry.state is ConfigEntryState.LOADED
    assert offline_entry.version == 1
    assert offline_entry.unique_id == "maria_example_com"
    assert offline_entry.data == DATA
    assert offline_entry.options == OPTIONS


async def test_entities_keep_their_identity(hass, refreshed_entry):
    entities = er.async_entries_for_config_entry(er.async_get(hass), ENTRY_ID)

    assert {
        (entity.entity_id, entity.unique_id, entity.translation_key)
        for entity in entities
    } == {(f"sensor.casa_{key}", f"{ENTRY_ID}_{NUMBER}_{key}", key) for key in SENSORS}


async def test_the_device_keeps_its_identity(hass, refreshed_entry):
    [device] = dr.async_entries_for_config_entry(dr.async_get(hass), ENTRY_ID)

    assert device.identifiers == {("enel_sp", f"{ENTRY_ID}_{NUMBER}")}
    assert device.name == "Casa"
    assert device.name_by_user == "Apartamento"
    assert device.manufacturer == "Enel"
    assert device.model == "Casa"
    assert device.serial_number == NUMBER


EXPECTED_STATES = {
    "bill_amount": (
        "290.7",
        {
            "days": 30,
            "device_class": "monetary",
            "friendly_name": "Apartamento Bill amount",
            "icms": 52.33,
            "interest": 0.68,
            "last_reset": "2026-08-01T00:00:00-03:00",
            "state_class": "total",
            "taxes": 25.32,
            "unit_of_measurement": "BRL",
        },
    ),
    "bill_consumption": (
        "300.0",
        {
            "daily_average": 10.0,
            "days": 30,
            "device_class": "energy",
            "friendly_name": "Apartamento Bill consumption",
            "last_reset": "2026-08-01T00:00:00-03:00",
            "state_class": "total",
            "unit_of_measurement": "kWh",
        },
    ),
    "bill_due_date": (
        "2026-08-10T03:00:00+00:00",
        {
            "device_class": "timestamp",
            "friendly_name": "Apartamento Bill due date",
        },
    ),
    "bill_status": (
        "open",
        {
            "device_class": "enum",
            "friendly_name": "Apartamento Bill status",
            "icon": "mdi:file-document-check-outline",
            "options": ["paid", "open", "overdue"],
            "portal_status": "Em aberto",
        },
    ),
    "bills_processing_date": (
        "2026-09-01T03:00:00+00:00",
        {
            "device_class": "timestamp",
            "friendly_name": "Apartamento Bills processing date",
            "icon": "mdi:calendar-sync-outline",
        },
    ),
    "energy_price": (
        "1.07062",
        {
            "bandeira_tarifaria": "Vermelha P1",
            "bandeira_tarifaria_month": "2026-09-01",
            "bandeira_tarifaria_surcharge": 0.04463,
            "friendly_name": "Apartamento Energy price",
            "icon": "mdi:cash-clock",
            "icms_rate": 18.0,
            "other_items": 9.39,
            "pis_cofins_rate": 5.0002,
            "price_before_taxes": 0.83401,
            "state_class": "measurement",
            "tariff": 0.78938,
            "tariff_class": "Residencial",
            "tariff_resolution": "RESOLUÇÃO HOMOLOGATÓRIA Nº 3.596",
            "tariff_source": "aneel",
            "tariff_subclass": "Residencial",
            "tariff_subgroup": "B1",
            "tariff_valid_from": "2026-07-04",
            "tax_bill_month": 8,
            "tax_bill_year": 2026,
            "te": 0.31696,
            "tusd": 0.47242,
            "unit_of_measurement": "BRL/kWh",
        },
    ),
    "last_portal_query": (
        "2026-09-01T12:30:00+00:00",
        {
            "device_class": "timestamp",
            "friendly_name": "Apartamento Last portal query",
            "icon": "mdi:cloud-check-outline",
        },
    ),
    "meter_reading": (
        "4600.0",
        {
            "device_class": "energy",
            "friendly_name": "Apartamento Meter reading",
            "icon": "mdi:counter",
            "state_class": "total_increasing",
            "unit_of_measurement": "kWh",
        },
    ),
    "open_bills_amount": (
        "290.7",
        {
            "device_class": "monetary",
            "friendly_name": "Apartamento Open bills amount",
            "unit_of_measurement": "BRL",
        },
    ),
    "open_bills_count": (
        "1",
        {
            "friendly_name": "Apartamento Open bills",
            "icon": "mdi:file-document-multiple-outline",
            "state_class": "measurement",
        },
    ),
    "tariff_flag": (
        "yellow",
        {
            "device_class": "enum",
            "friendly_name": "Apartamento Tariff flag",
            "icon": "mdi:flag-variant",
            "options": ["green", "yellow", "red_level_1", "red_level_2"],
        },
    ),
}
COMMON_ATTRIBUTES = {
    "attribution": "Data provided by Enel Distribuição São Paulo",
    "bill_month": 8,
    "bill_year": 2026,
    "installation_number": NUMBER,
    "meter_serial": "12345678",
}


@pytest.mark.parametrize(
    "key", [key for key in SENSORS if key != "bills_processing_date"]
)
async def test_the_saved_snapshot_gives_the_same_states(hass, offline_entry, key):
    value, attributes = EXPECTED_STATES[key]

    state = hass.states.get(f"sensor.casa_{key}")

    assert state.state == value
    assert state.attributes == COMMON_ATTRIBUTES | attributes


@pytest.mark.parametrize("key", [key for key in SENSORS if key != "last_portal_query"])
async def test_the_portal_answer_gives_the_same_states(hass, refreshed_entry, key):
    value, attributes = EXPECTED_STATES[key]

    state = hass.states.get(f"sensor.casa_{key}")

    assert state.state == value
    assert state.attributes == COMMON_ATTRIBUTES | attributes


async def test_a_snapshot_without_the_processing_date_is_still_read(
    hass, offline_entry
):
    state = hass.states.get("sensor.casa_bills_processing_date")

    assert state.state == "unknown"


async def test_a_flag_saved_as_unknown_is_still_read(
    hass, hass_storage, existing_entry, portal_is_down
):
    hass_storage[SNAPSHOT_KEY]["data"]["account"]["tariff_flag"] = "unknown"
    await hass.config_entries.async_setup(ENTRY_ID)

    await hass.async_block_till_done(wait_background_tasks=True)

    assert hass.states.get("sensor.casa_tariff_flag").state == "unknown"
    assert hass.states.get("sensor.casa_bill_amount").state == "290.7"


async def test_the_saved_session_is_resumed(aioclient_mock, refreshed_entry):
    portal_calls = [
        (str(url), headers)
        for _, url, _, headers in aioclient_mock.mock_calls
        if not str(url).startswith(ANEEL_URL)
    ]

    assert {url for url, _ in portal_calls} == {
        f"{SERVICES_URL}/{path}" for path in SERVICES
    }
    assert {headers["enel-jwt-token"] for _, headers in portal_calls} == {
        "stored.services.token"
    }


async def test_the_stored_files_keep_their_format(hass_storage, refreshed_entry):
    snapshot = hass_storage[SNAPSHOT_KEY]

    assert (snapshot["version"], snapshot["minor_version"]) == (1, 1)

    fetched_at = snapshot["data"].pop("fetched_at")
    [installation] = snapshot["data"]["installations"]
    processed_on = {bill.pop("processed_on") for bill in installation["bills"]}

    assert dt_util.parse_datetime(fetched_at) is not None
    assert processed_on == {"2026-09-01"}
    assert json.loads(json.dumps(snapshot["data"])) == {
        key: value for key, value in STORED_SNAPSHOT.items() if key != "fetched_at"
    }

    tokens = hass_storage[TOKENS_KEY]

    assert (tokens["version"], tokens["minor_version"]) == (1, 1)
    assert tokens["data"] == STORED_TOKENS


async def test_the_statistics_continue_the_stored_series(hass, refreshed_entry):
    series = await get_instance(hass).async_add_executor_job(
        statistics_during_period,
        hass,
        dt_util.utc_from_timestamp(0),
        None,
        {ENERGY_ID, COST_ID},
        "hour",
        None,
        {"state", "sum"},
    )

    assert {
        statistic_id: [
            (
                dt_util.utc_from_timestamp(row["start"]).isoformat(),
                row["state"],
                row["sum"],
            )
            for row in rows
        ]
        for statistic_id, rows in series.items()
    } == {
        ENERGY_ID: [
            ("2026-06-01T03:00:00+00:00", 3900.0, 350.0),
            ("2026-07-01T03:00:00+00:00", 4300.0, 750.0),
            ("2026-08-01T03:00:00+00:00", 4600.0, 1050.0),
        ],
        COST_ID: [
            ("2026-06-01T03:00:00+00:00", 350.10, 350.10),
            ("2026-07-01T03:00:00+00:00", 420.80, 770.90),
            ("2026-08-01T03:00:00+00:00", 290.70, 1061.60),
        ],
    }


async def test_the_statistics_keep_their_metadata(hass, refreshed_entry):
    metadata = await get_instance(hass).async_add_executor_job(
        list_statistic_ids, hass, {ENERGY_ID, COST_ID}
    )

    assert {
        (
            item["statistic_id"],
            item["source"],
            item["name"],
            item["statistics_unit_of_measurement"],
            item["unit_class"],
            item["has_sum"],
            item["mean_type"],
        )
        for item in metadata
    } == {
        (
            ENERGY_ID,
            "enel_sp",
            "Casa Bill consumption",
            "kWh",
            "energy",
            True,
            StatisticMeanType.NONE,
        ),
        (
            COST_ID,
            "enel_sp",
            "Casa Bill amount",
            "BRL",
            None,
            True,
            StatisticMeanType.NONE,
        ),
    }


async def test_a_session_saved_expired_renews_with_the_refresh_token(
    hass, hass_storage, existing_entry, portal_answers, aioclient_mock
):
    hass_storage[TOKENS_KEY]["data"]["services_token_expires_at"] = 1_700_000_000
    refresh_url = (
        "https://exp-generate-token-pro.de-c1.eu1.cloudhub.io/api/refreshTokenUid/Get"
    )
    aioclient_mock.post(refresh_url, status=503)
    await hass.config_entries.async_setup(ENTRY_ID)
    await hass.async_block_till_done(wait_background_tasks=True)

    [body] = [
        data for _, url, data, _ in aioclient_mock.mock_calls if str(url) == refresh_url
    ]

    assert body["refresh_token"] == "stored-refresh-token"
