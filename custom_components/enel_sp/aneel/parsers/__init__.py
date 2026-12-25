"""Leitura das respostas da ANEEL, a única parte que conhece os nomes delas."""

from .bandeira_tarifaria_parser import parse_bandeira_tarifaria_surcharges
from .search_parser import parse_records
from .tariff_parser import parse_tariffs

__all__ = [
    "parse_bandeira_tarifaria_surcharges",
    "parse_records",
    "parse_tariffs",
]
