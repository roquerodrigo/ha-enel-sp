import pytest

from custom_components.enel_sp.api import EnelSpApiClientError
from custom_components.enel_sp.api.parsers import parse_account
from custom_components.enel_sp.models import EnelSpTariffFlag


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("VERDE", EnelSpTariffFlag.GREEN),
        ("AMARELA", EnelSpTariffFlag.YELLOW),
        ("VERMELHA", EnelSpTariffFlag.RED_LEVEL_1),
        ("VERMELHA1", EnelSpTariffFlag.RED_LEVEL_1),
        ("VERMELHA2", EnelSpTariffFlag.RED_LEVEL_2),
        (" amarela ", EnelSpTariffFlag.YELLOW),
        ("", EnelSpTariffFlag.UNKNOWN),
        ("AZUL", EnelSpTariffFlag.UNKNOWN),
        (None, EnelSpTariffFlag.UNKNOWN),
    ],
)
def test_tariff_flag_is_mapped_from_the_portal_code(code, expected):
    assert parse_account("id", {"E_BANDEIRA": code}).tariff_flag is expected


def test_missing_texts_are_empty():
    account = parse_account(
        "id",
        {
            "E_NOME": "Maria",
            "E_SOBRENOME": None,
            "ET_INST": [{"ANLAGE": "0123456789", "APELIDO": None, "SERIE": None}],
        },
    )
    assert account.name == "Maria"
    [installation] = account.installations
    assert installation.name == "0123456789"
    assert installation.meter_serial == ""


def test_an_account_without_installations_is_accepted():
    assert parse_account("id", {"ET_INST": None}).installations == ()


@pytest.mark.parametrize("rows", ["text", ["text"], [{"ANLAGE": 123}]])
def test_an_unknown_format_is_not_an_account_without_installations(rows):
    with pytest.raises(EnelSpApiClientError, match="Failed to parse the account"):
        parse_account("id", {"ET_INST": rows})
