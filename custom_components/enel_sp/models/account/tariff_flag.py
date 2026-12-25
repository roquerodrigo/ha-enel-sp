"""Bandeira tarifária em vigor para a conta do cliente."""

from enum import StrEnum


class EnelSpTariffFlag(StrEnum):
    """Nível de cobrança extra que a ANEEL aplica ao consumo do mês."""

    GREEN = "green"
    YELLOW = "yellow"
    RED_LEVEL_1 = "red_level_1"
    RED_LEVEL_2 = "red_level_2"
    UNKNOWN = "unknown"
