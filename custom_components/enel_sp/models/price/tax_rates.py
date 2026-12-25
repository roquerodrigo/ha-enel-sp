"""Alíquotas dos tributos que a Enel cobra por kWh."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class EnelSpTaxRates:
    """ICMS e PIS/COFINS efetivos, como frações do valor com tributos."""

    icms: float
    pis_cofins: float

    @property
    def gross_up_factor(self) -> float:
        """Retorna o multiplicador que leva um valor sem tributos ao valor cobrado."""
        return 1 / ((1 - self.icms) * (1 - self.pis_cofins))
