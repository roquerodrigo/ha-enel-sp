from dataclasses import replace
from datetime import UTC, date, datetime

import pytest
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import (
    list_statistic_ids,
    statistics_during_period,
)
from homeassistant.util import dt as dt_util
from pytest_homeassistant.components.recorder.common import async_wait_recording_done

from custom_components.enel_sp.models import EnelSpInstallationData
from custom_components.enel_sp.statistics import EnelSpStatisticsImporter

from ..conftest import ACTIVE_INSTALLATION, make_bill

ENERGY_ID = "enel_sp:0123456789_energy"
COST_ID = "enel_sp:0123456789_cost"
NOVEMBER = make_bill(2026, 11, 100.10, 110, 1110)
DECEMBER = make_bill(2026, 12, 200.20, 120, 1230)
JANUARY = make_bill(2027, 1, 300.30, 130, 1360)
FEBRUARY = make_bill(2027, 2, 400.40, 140, 1500)


@pytest.fixture
def import_bills(recorder_mock, hass):
    """Importa as contas, como numa nova consulta, e espera o recorder gravar."""
    previous = {}

    async def _import(*bills, is_first_query=False) -> None:
        if is_first_query:
            previous.clear()
        installations = {
            ACTIVE_INSTALLATION.number: EnelSpInstallationData(
                installation=ACTIVE_INSTALLATION, bills=bills
            )
        }
        await EnelSpStatisticsImporter(hass).async_import(installations, previous)
        previous.update(installations)
        await async_wait_recording_done(hass)

    return _import


@pytest.fixture
def stored_series(recorder_mock, hass):
    """Lê de volta do recorder as linhas ``(início, estado, soma)`` de uma série."""

    async def _read(statistic_id: str) -> list[tuple]:
        series = await get_instance(hass).async_add_executor_job(
            statistics_during_period,
            hass,
            dt_util.utc_from_timestamp(0),
            None,
            {statistic_id},
            "hour",
            None,
            {"state", "sum"},
        )
        return [
            (
                dt_util.as_local(dt_util.utc_from_timestamp(row["start"])).date(),
                row["state"],
                row["sum"],
            )
            for row in series.get(statistic_id, [])
        ]

    return _read


async def test_first_import_writes_every_bill(import_bills, stored_series):
    await import_bills(NOVEMBER, DECEMBER, JANUARY)
    assert await stored_series(ENERGY_ID) == [
        (date(2026, 11, 1), 1110, 110),
        (date(2026, 12, 1), 1230, 230),
        (date(2027, 1, 1), 1360, 360),
    ]
    assert await stored_series(COST_ID) == [
        (date(2026, 11, 1), 100.10, 100.10),
        (date(2026, 12, 1), 200.20, 300.30),
        (date(2027, 1, 1), 300.30, 600.60),
    ]


async def test_a_new_bill_continues_the_series(import_bills, stored_series):
    await import_bills(NOVEMBER, DECEMBER)
    await import_bills(NOVEMBER, DECEMBER, JANUARY)
    assert [row[2] for row in await stored_series(ENERGY_ID)] == [110, 230, 360]


async def test_a_month_that_left_the_portal_keeps_the_sum(import_bills, stored_series):
    await import_bills(NOVEMBER, DECEMBER)
    await import_bills(DECEMBER, JANUARY)
    assert [row[2] for row in await stored_series(ENERGY_ID)] == [110, 230, 360]
    assert [row[2] for row in await stored_series(COST_ID)] == [100.10, 300.30, 600.60]


async def test_the_same_bills_change_nothing(import_bills, stored_series, caplog):
    await import_bills(NOVEMBER, DECEMBER)
    before = await stored_series(ENERGY_ID)
    caplog.clear()
    await import_bills(NOVEMBER, DECEMBER)
    assert await stored_series(ENERGY_ID) == before
    assert "months of statistics" not in caplog.text


async def test_a_revised_bill_corrects_the_months_after_it(import_bills, stored_series):
    await import_bills(NOVEMBER, DECEMBER, JANUARY)
    revised = replace(DECEMBER, consumption=100, amount=180.0, meter_reading=1210)
    await import_bills(NOVEMBER, revised, JANUARY)
    assert await stored_series(ENERGY_ID) == [
        (date(2026, 11, 1), 1110, 110),
        (date(2026, 12, 1), 1210, 210),
        (date(2027, 1, 1), 1360, 340),
    ]
    assert [row[1:] for row in await stored_series(COST_ID)] == [
        (100.10, 100.10),
        (180.0, 280.10),
        (300.30, 580.40),
    ]


async def test_a_revised_consumption_with_the_same_reading_is_corrected(
    import_bills, stored_series
):
    await import_bills(NOVEMBER, DECEMBER, JANUARY)
    await import_bills(NOVEMBER, replace(DECEMBER, consumption=100), JANUARY)
    assert await stored_series(ENERGY_ID) == [
        (date(2026, 11, 1), 1110, 110),
        (date(2026, 12, 1), 1230, 210),
        (date(2027, 1, 1), 1360, 340),
    ]


async def test_a_stored_month_that_disagrees_with_the_bill_is_corrected(
    import_bills, stored_series
):
    await import_bills(NOVEMBER, DECEMBER, JANUARY)
    revised = replace(DECEMBER, consumption=100, amount=180.0, meter_reading=1210)
    await import_bills(NOVEMBER, revised, JANUARY, is_first_query=True)
    assert [row[1:] for row in await stored_series(ENERGY_ID)] == [
        (1110, 110),
        (1210, 210),
        (1360, 340),
    ]
    assert [row[2] for row in await stored_series(COST_ID)] == [100.10, 280.10, 580.40]


@pytest.fixture
def adjust_sum(recorder_mock, hass):
    """Ajusta uma soma como as ferramentas de estatísticas do Home Assistant."""

    async def _adjust(statistic_id: str, month: date, amount: float, unit: str) -> None:
        get_instance(hass).async_adjust_statistics(
            statistic_id, dt_util.start_of_local_day(month), amount, unit
        )
        await async_wait_recording_done(hass)

    return _adjust


async def test_a_sum_adjusted_by_hand_survives_the_next_imports(
    hass, import_bills, stored_series, adjust_sum
):
    await import_bills(NOVEMBER, DECEMBER, JANUARY)
    await adjust_sum(ENERGY_ID, date(2026, 12, 1), -20, "kWh")
    await adjust_sum(COST_ID, date(2026, 12, 1), -50, "BRL")
    energy, cost = await stored_series(ENERGY_ID), await stored_series(COST_ID)
    assert [row[2] for row in energy] == [110, 210, 340]
    assert [row[2] for row in cost] == pytest.approx([100.10, 250.30, 550.60])

    await import_bills(NOVEMBER, DECEMBER, JANUARY)
    assert await stored_series(ENERGY_ID) == energy
    assert await stored_series(COST_ID) == cost

    revised = replace(NOVEMBER, consumption=105, meter_reading=1105, amount=90.10)
    await import_bills(revised, DECEMBER, JANUARY, FEBRUARY)
    assert [row[2] for row in await stored_series(ENERGY_ID)] == [105, 205, 335, 475]
    assert [row[2] for row in await stored_series(COST_ID)] == pytest.approx(
        [90.10, 240.30, 540.60, 941.0]
    )


async def test_an_adjusted_first_month_keeps_its_offset(
    import_bills, stored_series, adjust_sum
):
    await import_bills(NOVEMBER, DECEMBER)
    await adjust_sum(ENERGY_ID, date(2026, 11, 1), 1000, "kWh")
    await import_bills(NOVEMBER, DECEMBER, JANUARY)
    assert [row[2] for row in await stored_series(ENERGY_ID)] == [1110, 1230, 1360]


async def test_months_published_while_home_assistant_was_off_enter_in_order(
    import_bills, stored_series
):
    await import_bills(NOVEMBER, JANUARY)
    await import_bills(NOVEMBER, DECEMBER, JANUARY, FEBRUARY)
    assert await stored_series(ENERGY_ID) == [
        (date(2026, 11, 1), 1110, 110),
        (date(2026, 12, 1), 1230, 230),
        (date(2027, 1, 1), 1360, 360),
        (date(2027, 2, 1), 1500, 500),
    ]


async def test_a_month_without_a_value_is_skipped_until_it_arrives(
    import_bills, stored_series
):
    unknown = replace(DECEMBER, consumption=None, amount=None, meter_reading=None)
    await import_bills(NOVEMBER, unknown, JANUARY)
    assert await stored_series(ENERGY_ID) == [
        (date(2026, 11, 1), 1110, 110),
        (date(2027, 1, 1), 1360, 240),
    ]
    assert [row[0].month for row in await stored_series(COST_ID)] == [11, 1]

    await import_bills(NOVEMBER, DECEMBER, JANUARY)
    assert [row[2] for row in await stored_series(ENERGY_ID)] == [110, 230, 360]


async def test_a_value_the_portal_stopped_informing_is_kept(
    import_bills, stored_series
):
    await import_bills(NOVEMBER, DECEMBER, JANUARY)
    before = await stored_series(ENERGY_ID), await stored_series(COST_ID)
    unknown = replace(DECEMBER, consumption=None, amount=None, meter_reading=None)
    await import_bills(NOVEMBER, unknown, JANUARY)
    assert (await stored_series(ENERGY_ID), await stored_series(COST_ID)) == before


async def test_one_series_does_not_wait_for_the_value_of_the_other(
    import_bills, stored_series
):
    await import_bills(NOVEMBER, replace(DECEMBER, amount=None))
    assert len(await stored_series(ENERGY_ID)) == 2
    assert len(await stored_series(COST_ID)) == 1
    await import_bills(NOVEMBER, DECEMBER)
    assert [row[2] for row in await stored_series(COST_ID)] == [100.10, 300.30]


async def test_a_month_without_a_reading_has_a_sum_and_no_state(
    import_bills, stored_series
):
    await import_bills(replace(NOVEMBER, meter_reading=None), DECEMBER)
    assert await stored_series(ENERGY_ID) == [
        (date(2026, 11, 1), None, 110),
        (date(2026, 12, 1), 1230, 230),
    ]


async def test_two_bills_of_the_same_month_add_up(import_bills, stored_series):
    await import_bills(NOVEMBER, replace(NOVEMBER, consumption=5, meter_reading=1115))
    assert await stored_series(ENERGY_ID) == [(date(2026, 11, 1), 1115, 115)]


@pytest.mark.parametrize("new_time_zone", ["America/Manaus", "Europe/Madrid"])
async def test_a_new_time_zone_does_not_duplicate_the_months(
    hass, import_bills, stored_series, new_time_zone
):
    await hass.config.async_set_time_zone("America/Sao_Paulo")
    await import_bills(NOVEMBER, DECEMBER)
    await hass.config.async_set_time_zone(new_time_zone)
    before = await stored_series(ENERGY_ID)
    await import_bills(NOVEMBER, DECEMBER, JANUARY)
    assert await stored_series(ENERGY_ID) == [*before, (date(2027, 1, 1), 1360, 360)]


async def test_a_zero_left_by_a_missing_value_is_corrected(
    hass, import_bills, stored_series
):
    await import_bills(NOVEMBER, replace(DECEMBER, consumption=0, meter_reading=0))
    assert [row[2] for row in await stored_series(ENERGY_ID)] == [110, 110]
    await import_bills(NOVEMBER, DECEMBER)
    assert await stored_series(ENERGY_ID) == [
        (date(2026, 11, 1), 1110, 110),
        (date(2026, 12, 1), 1230, 230),
    ]


async def test_an_import_without_bills_keeps_the_series(import_bills, stored_series):
    await import_bills(NOVEMBER)
    await import_bills()
    assert [row[2] for row in await stored_series(ENERGY_ID)] == [110]


async def test_the_months_start_at_the_local_midnight(
    hass, setup_integration, stored_series
):
    await async_wait_recording_done(hass)
    assert [row[0] for row in await stored_series(ENERGY_ID)] == [
        date(2026, 6, 1),
        date(2026, 7, 1),
        date(2026, 8, 1),
    ]
    assert dt_util.start_of_local_day(date(2026, 6, 1)) == datetime(
        2026, 6, 1, 7, tzinfo=UTC
    )


async def test_the_series_follow_a_renamed_installation(hass, setup_integration):
    await async_wait_recording_done(hass)

    async def _names() -> dict[str, str]:
        metadata = await get_instance(hass).async_add_executor_job(
            list_statistic_ids, hass, {ENERGY_ID, COST_ID}
        )
        return {item["statistic_id"]: item["name"] for item in metadata}

    assert await _names() == {
        ENERGY_ID: "Casa Bill consumption",
        COST_ID: "Casa Bill amount",
    }
    renamed = EnelSpInstallationData(
        installation=replace(ACTIVE_INSTALLATION, nickname="Praia"), bills=()
    )
    await EnelSpStatisticsImporter(hass).async_import(
        {ACTIVE_INSTALLATION.number: renamed}, {}
    )
    await async_wait_recording_done(hass)
    assert await _names() == {
        ENERGY_ID: "Praia Bill consumption",
        COST_ID: "Praia Bill amount",
    }
