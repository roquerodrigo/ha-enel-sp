"""Tarifas e bandeiras da Enel São Paulo publicadas pela ANEEL."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .aneel_tariff import EnelSpAneelTariff
    from .bandeira_tarifaria_surcharge import EnelSpBandeiraTarifariaSurcharge


@dataclass(frozen=True, slots=True)
class EnelSpTariffCatalog:
    """Tarifas de aplicação das classes de baixa tensão e os adicionais de bandeira."""

    tariffs: tuple[EnelSpAneelTariff, ...]
    bandeira_tarifaria_surcharges: tuple[EnelSpBandeiraTarifariaSurcharge, ...]
