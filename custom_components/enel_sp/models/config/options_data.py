"""Formato tipado das opções graváveis pelo options flow."""

from typing import NotRequired, TypedDict


class EnelSpOptionsData(TypedDict, total=False):
    """Formato das opções graváveis pelo options flow."""

    scan_interval: NotRequired[int]
