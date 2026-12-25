from dataclasses import replace

import pytest

from custom_components.enel_sp.models import EnelSpBillComposition
from custom_components.enel_sp.pricing.tax_rates import deduce_tax_rates

from ..conftest import AUGUST_COMPOSITION, BILLS, make_bill


def test_tax_rates_are_undefined_without_a_taxable_base():
    assert (
        deduce_tax_rates(
            replace(BILLS[-1], icms=AUGUST_COMPOSITION.supply_amount),
            AUGUST_COMPOSITION,
        )
        is None
    )
    assert deduce_tax_rates(BILLS[-1], replace(AUGUST_COMPOSITION, taxes=0.0)) is None


def test_tax_rates_without_icms():
    composition = replace(AUGUST_COMPOSITION, taxes=10.0)
    tax_rates = deduce_tax_rates(
        replace(BILLS[-1], icms=0.0, icms_rate=0.0), composition
    )
    assert tax_rates is not None
    assert tax_rates.icms == 0.0
    assert tax_rates.gross_up_factor == pytest.approx(
        1 / (1 - 10.0 / composition.supply_amount)
    )


def test_tax_rates_match_a_real_bill():
    bill = replace(make_bill(2026, 7, 441.06, 415, 0), icms=76.29, icms_rate=18.0)
    composition = EnelSpBillComposition(
        year=2026,
        month=7,
        energy=116.11,
        distribution=87.24,
        transmission=25.40,
        sector_charges=81.09,
        losses=19.89,
        taxes=94.16,
        other_items=17.17,
    )
    tax_rates = deduce_tax_rates(bill, composition)
    assert tax_rates is not None
    assert composition.supply_amount == 423.89
    assert tax_rates.pis_cofins == pytest.approx(17.87 / 347.60)
    assert 415 * (0.46394 + 0.31182) * tax_rates.gross_up_factor == pytest.approx(
        413.87, abs=0.05
    )


@pytest.mark.parametrize("missing", ["icms", "icms_rate"])
def test_tax_rates_are_undefined_without_the_icms(missing):
    bill = replace(BILLS[-1], **{missing: None})
    assert deduce_tax_rates(bill, AUGUST_COMPOSITION) is None


@pytest.mark.parametrize("missing", ["taxes", "losses", "energy"])
def test_tax_rates_are_undefined_without_a_part_of_the_supply(missing):
    composition = replace(AUGUST_COMPOSITION, **{missing: None})
    assert deduce_tax_rates(BILLS[-1], composition) is None


def test_tax_rates_never_take_the_whole_amount():
    assert (
        deduce_tax_rates(replace(BILLS[-1], icms_rate=100), AUGUST_COMPOSITION) is None
    )
    only_taxes = replace(
        AUGUST_COMPOSITION,
        energy=0.0,
        distribution=0.0,
        transmission=0.0,
        sector_charges=0.0,
        losses=0.0,
    )
    assert deduce_tax_rates(BILLS[-1], only_taxes) is None
