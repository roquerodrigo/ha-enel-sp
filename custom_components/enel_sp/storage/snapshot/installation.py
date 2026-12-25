"""Formato salvo de uma instalação."""

from typing import TypedDict


class EnelSpStoredInstallation(TypedDict):
    """Instalação como fica em disco."""

    number: str
    nickname: str
    address: str
    partner: str
    contract: str
    contract_account: str
    voltage_level: str
    meter_serial: str
    move_in: str
    move_out: str
