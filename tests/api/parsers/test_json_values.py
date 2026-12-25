import pytest

from custom_components.enel_sp.api.parsers.json_values import read_number, read_text


@pytest.mark.parametrize(
    ("value", "expected"),
    [(12, 12.0), (12.5, 12.5), ("18", 18.0), (" 0.68 ", 0.68), (0, 0.0), ("0", 0.0)],
)
def test_numbers_may_come_as_text(value, expected):
    assert read_number(value) == expected


@pytest.mark.parametrize(
    "value",
    [None, "", " ", "n/d", "1.234,56", "nan", float("inf"), True, [1], {"x": 1}],
)
def test_what_is_not_a_number_is_none(value):
    assert read_number(value) is None
    assert read_number(value, 2) is None


def test_numbers_are_rounded_on_request():
    assert read_number(1.23456, 2) == 1.23


@pytest.mark.parametrize("value", [None, 12, ["x"]])
def test_what_is_not_text_is_empty(value):
    assert read_text(value) == ""
