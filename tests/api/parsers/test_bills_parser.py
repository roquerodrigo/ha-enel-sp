from datetime import date

import pytest

from custom_components.enel_sp.api import EnelSpApiClientError
from custom_components.enel_sp.api.parsers import parse_bills

ROW = {
    "BILLING_PERIOD": "2026/08",
    "VALOR_TOTAL": 290.70,
    "VALOR_CONSUMO": 300,
    "VALOR_DIAS": 30,
    "VALOR_CONSUMO_DIA": 10,
    "VENCIMENTO": "20260915",
    "STATUS": "Paga",
    "VALOR_LEIT_PER1": 4600,
    "VALOR_ICMS": "18",
    "VALOR_ICMS_FAT": 50.25,
    "VALOR_DIAS_FAT": 236.81,
    "VALOR_IMPO": 20.15,
    "VALOR_JUROS": "0.68",
    "DATA_PROC": "20260901",
}
FIELD_BY_COLUMN = {
    "VALOR_TOTAL": "amount",
    "VALOR_CONSUMO": "consumption",
    "VALOR_DIAS": "days",
    "VALOR_CONSUMO_DIA": "daily_consumption",
    "VALOR_LEIT_PER1": "meter_reading",
    "VALOR_ICMS": "icms_rate",
    "VALOR_ICMS_FAT": "icms",
    "VALOR_DIAS_FAT": "energy_amount",
    "VALOR_IMPO": "taxes",
    "VALOR_JUROS": "interest",
}


TAX_COLUMNS = {"VALOR_ICMS", "VALOR_ICMS_FAT", "VALOR_IMPO"}


@pytest.mark.parametrize("column", sorted(TAX_COLUMNS))
@pytest.mark.parametrize("value", [None, "", " "])
def test_a_blank_tax_was_not_charged(column, value):
    [bill] = parse_bills({"ET_HISTORICO": [{**ROW, column: value}]})

    assert getattr(bill, FIELD_BY_COLUMN[column]) == 0

    row = {key: item for key, item in ROW.items() if key != column}
    [bill] = parse_bills({"ET_HISTORICO": [row]})

    assert getattr(bill, FIELD_BY_COLUMN[column]) == 0


@pytest.mark.parametrize("column", sorted(TAX_COLUMNS))
def test_an_unreadable_tax_is_none(column):
    [bill] = parse_bills({"ET_HISTORICO": [{**ROW, column: "n/d"}]})

    assert getattr(bill, FIELD_BY_COLUMN[column]) is None


@pytest.mark.parametrize("column", sorted(FIELD_BY_COLUMN.keys() - TAX_COLUMNS))
@pytest.mark.parametrize("value", [None, "", "n/d"])
def test_a_missing_number_is_none_and_spares_the_rest(column, value):
    field = FIELD_BY_COLUMN[column]
    [complete] = parse_bills({"ET_HISTORICO": [ROW]})
    [bill] = parse_bills({"ET_HISTORICO": [{**ROW, column: value}]})

    assert getattr(bill, field) is None
    assert all(
        getattr(bill, other) == getattr(complete, other)
        for other in FIELD_BY_COLUMN.values()
        if other != field
    )


def test_an_absent_number_is_none():
    [bill] = parse_bills({"ET_HISTORICO": [{"BILLING_PERIOD": "2026/08"}]})

    assert bill.meter_reading is None
    assert bill.days is None


def test_a_zero_is_kept():
    [bill] = parse_bills({"ET_HISTORICO": [{**ROW, "VALOR_CONSUMO": 0}]})

    assert bill.consumption == 0


@pytest.mark.parametrize("value", [None, "", "00000000", "20261345", 20260915])
@pytest.mark.parametrize(
    ("column", "field"), [("VENCIMENTO", "due_date"), ("DATA_PROC", "processed_on")]
)
def test_an_unreadable_date_is_none(column, field, value):
    [bill] = parse_bills({"ET_HISTORICO": [{**ROW, column: value}]})

    assert getattr(bill, field) is None
    assert bill.amount == 290.70


def test_the_dates_are_read():
    [bill] = parse_bills({"ET_HISTORICO": [ROW]})

    assert bill.due_date == date(2026, 9, 15)
    assert bill.processed_on == date(2026, 9, 1)


@pytest.mark.parametrize(
    "broken",
    ["text", None, {**ROW, "BILLING_PERIOD": "2026/13"}, {"BILLING_PERIOD": 202608}],
)
def test_an_unreadable_row_does_not_take_the_others_down(broken):
    bills = parse_bills({"ET_HISTORICO": [broken, ROW]})

    assert [(bill.year, bill.month) for bill in bills] == [(2026, 8)]


@pytest.mark.parametrize(
    "rows", ["text", {"item": ROW}, ["text"], [{**ROW, "BILLING_PERIOD": "08/2026"}]]
)
def test_an_unknown_format_is_not_an_empty_history(rows):
    with pytest.raises(EnelSpApiClientError, match="Failed to parse the usage history"):
        parse_bills({"ET_HISTORICO": rows})


@pytest.mark.parametrize("rows", [None, [], [{"BILLING_PERIOD": ""}], [{}]])
def test_a_new_installation_has_no_bills(rows):
    assert parse_bills({"ET_HISTORICO": rows}) == ()
