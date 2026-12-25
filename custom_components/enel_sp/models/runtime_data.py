"""Dados de execução guardados na config entry."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

    from ..coordinators import EnelSpPortalCoordinator, EnelSpTariffCoordinator


@dataclass(frozen=True, slots=True)
class EnelSpData:
    """O que uma entry carregada da Enel São Paulo guarda."""

    coordinator: EnelSpPortalCoordinator
    tariff_coordinator: EnelSpTariffCoordinator


type EnelSpConfigEntry = ConfigEntry[EnelSpData]
