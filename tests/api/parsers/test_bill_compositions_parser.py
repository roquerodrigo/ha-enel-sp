import pytest

from custom_components.enel_sp.api import EnelSpApiClientError
from custom_components.enel_sp.api.parsers import parse_bill_compositions

ROW = {
    "BILLING_PERIOD": "08/2026",
    "ENERGIA": 84.21,
    "DISTRIBUICAO": 62.12,
    "TRANSMISSAO": 18.94,
    "ENCARGOS": 59.56,
    "TRIBUTOS": 68.94,
    "DEMAIS_ITENS": 0.29,
    "PERDAS": 14.39,
}


def test_an_unreadable_row_does_not_take_the_others_down():
    compositions = parse_bill_compositions(
        {"ET_COMPOSICAO": ["text", {**ROW, "BILLING_PERIOD": "13/2026"}, ROW]}
    )
    assert [(item.year, item.month) for item in compositions] == [(2026, 8)]


def test_an_unreadable_part_is_none_and_leaves_the_supply_amount_unknown():
    [composition] = parse_bill_compositions(
        {"ET_COMPOSICAO": [{**ROW, "PERDAS": "n/d"}]}
    )
    assert composition.losses is None
    assert composition.energy == 84.21
    assert composition.supply_amount is None


def test_an_unknown_format_is_an_error():
    with pytest.raises(EnelSpApiClientError, match="the bill composition"):
        parse_bill_compositions({"ET_COMPOSICAO": [{**ROW, "BILLING_PERIOD": "x"}]})


@pytest.mark.parametrize("column", sorted(ROW.keys() - {"BILLING_PERIOD"}))
@pytest.mark.parametrize("value", [None, ""])
def test_a_blank_part_was_not_charged(column, value):
    [composition] = parse_bill_compositions({"ET_COMPOSICAO": [{**ROW, column: value}]})
    charged = sum(
        item
        for key, item in ROW.items()
        if key not in {"BILLING_PERIOD", "DEMAIS_ITENS", column}
    )
    assert composition.supply_amount == pytest.approx(charged)
    assert composition.other_items == (0 if column == "DEMAIS_ITENS" else 0.29)
