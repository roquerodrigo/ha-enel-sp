"""Composição do valor de uma conta mensal, como a Enel a discrimina."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class EnelSpBillComposition:
    """
    Parcelas em BRL que somam o valor de uma conta.

    ``taxes`` reúne o ICMS, o PIS e a COFINS; ``other_items`` reúne o que não é
    cobrado por kWh, como a contribuição de iluminação pública, créditos e ajustes.
    """

    year: int
    month: int
    energy: float | None
    distribution: float | None
    transmission: float | None
    sector_charges: float | None
    losses: float | None
    taxes: float | None
    other_items: float | None

    @property
    def supply_amount(self) -> float | None:
        """Retorna o valor do fornecimento, com os tributos que incidem nele."""
        parts = (
            self.energy,
            self.distribution,
            self.transmission,
            self.sector_charges,
            self.losses,
            self.taxes,
        )
        known = [part for part in parts if part is not None]
        return round(sum(known), 2) if len(known) == len(parts) else None
