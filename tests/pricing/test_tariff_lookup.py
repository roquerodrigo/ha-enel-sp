from dataclasses import replace
from datetime import date

from custom_components.enel_sp.pricing.tariff_lookup import (
    find_bandeira_tarifaria_surcharge,
    find_billed_series,
    find_tariff,
)

from ..conftest import (
    AUGUST_BANDEIRA_TARIFARIA,
    BILLS,
    CATALOG,
    CURRENT_RESIDENTIAL_TARIFF,
    CURRENT_SOCIAL_DISCOUNT_TARIFF,
    PREVIOUS_RESIDENTIAL_TARIFF,
    RESIDENTIAL_SERIES,
    SEPTEMBER_BANDEIRA_TARIFARIA,
)


def test_catalog_finds_the_class_of_the_latest_bill_with_a_single_tariff():
    assert find_billed_series(CATALOG, BILLS) == RESIDENTIAL_SERIES


def test_catalog_prefers_the_base_subclass_among_equal_tariffs():
    catalog = replace(CATALOG, tariffs=(CURRENT_SOCIAL_DISCOUNT_TARIFF,))
    assert (
        find_billed_series(catalog, BILLS[-1:]) == CURRENT_SOCIAL_DISCOUNT_TARIFF.series
    )
    assert find_billed_series(CATALOG, BILLS[-1:]) == RESIDENTIAL_SERIES


def test_catalog_skips_bills_that_mix_two_tariffs():
    assert find_billed_series(CATALOG, BILLS[1:2]) is None
    assert find_billed_series(CATALOG, BILLS[:2]) == RESIDENTIAL_SERIES


def test_catalog_skips_bills_without_consumption():
    empty_bill = replace(BILLS[-1], consumption=0, energy_amount=0.0)
    assert find_billed_series(CATALOG, (empty_bill,)) is None


def test_catalog_returns_the_tariff_in_force_on_the_day():
    assert (
        find_tariff(CATALOG, RESIDENTIAL_SERIES, date(2026, 7, 3))
        == PREVIOUS_RESIDENTIAL_TARIFF
    )
    assert (
        find_tariff(CATALOG, RESIDENTIAL_SERIES, date(2026, 7, 4))
        == CURRENT_RESIDENTIAL_TARIFF
    )


def test_catalog_keeps_the_latest_tariff_after_it_expires():
    assert (
        find_tariff(CATALOG, RESIDENTIAL_SERIES, date(2027, 8, 1))
        == CURRENT_RESIDENTIAL_TARIFF
    )


def test_catalog_has_no_tariff_before_the_first_one():
    assert find_tariff(CATALOG, RESIDENTIAL_SERIES, date(2025, 1, 1)) is None
    assert find_tariff(CATALOG, ("B3", "x", "y"), date(2026, 9, 1)) is None


def test_catalog_returns_the_bandeira_tarifaria_of_the_month():
    assert (
        find_bandeira_tarifaria_surcharge(CATALOG, date(2026, 8, 31))
        == AUGUST_BANDEIRA_TARIFARIA
    )
    assert (
        find_bandeira_tarifaria_surcharge(CATALOG, date(2026, 10, 15))
        == SEPTEMBER_BANDEIRA_TARIFARIA
    )
    assert find_bandeira_tarifaria_surcharge(CATALOG, date(2026, 7, 31)) is None
