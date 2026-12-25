"""Cálculo do preço da energia de uma instalação."""

from typing import TYPE_CHECKING

from ..models import EnelSpEnergyPrice, EnelSpEnergyPriceSource
from .tariff_lookup import (
    find_bandeira_tarifaria_surcharge,
    find_billed_series,
    find_tariff,
)
from .tax_rates import deduce_tax_rates

if TYPE_CHECKING:
    from datetime import date

    from ..models import (
        EnelSpAneelTariff,
        EnelSpBill,
        EnelSpBillComposition,
        EnelSpInstallationData,
        EnelSpTariffCatalog,
        EnelSpTaxRates,
    )


class EnelSpEnergyPriceCalculator:
    """
    Combina as contas da instalação com o catálogo da ANEEL em um preço por kWh.

    A classe de consumo e as alíquotas saem das contas da própria instalação, e a
    tarifa e a bandeira em vigor saem da ANEEL. Sem catálogo, ou quando nenhuma conta
    fecha com uma tarifa homologada (como na tarifa social, cobrada por faixas), a
    tarifa efetiva da conta mais recente toma o lugar da homologada.
    """

    def __init__(self, catalog: EnelSpTariffCatalog | None) -> None:
        """Inicializa."""
        self._catalog = catalog

    def calculate(
        self, data: EnelSpInstallationData, day: date
    ) -> EnelSpEnergyPrice | None:
        """Retorna o preço do kWh no dia, ou None se as contas não bastam."""
        taxed = _latest_taxed_bill(data)
        if taxed is None:
            return None
        tax_bill, composition, tax_rates = taxed
        tariff = self._aneel_tariff(data, day)
        if tariff is not None:
            tariff_rate = tariff.rate
            source = EnelSpEnergyPriceSource.ANEEL
        else:
            billed_rate = _billed_rate(data)
            if billed_rate is None:
                return None
            tariff_rate = billed_rate
            source = EnelSpEnergyPriceSource.BILL
        return EnelSpEnergyPrice(
            tariff_rate=tariff_rate,
            source=source,
            tariff=tariff,
            bandeira_tarifaria_surcharge=(
                find_bandeira_tarifaria_surcharge(self._catalog, day)
                if self._catalog
                else None
            ),
            tax_rates=tax_rates,
            tax_bill=tax_bill,
            other_items=composition.other_items,
        )

    def _aneel_tariff(
        self, data: EnelSpInstallationData, day: date
    ) -> EnelSpAneelTariff | None:
        """Retorna a tarifa em vigor da classe em que as contas foram faturadas."""
        if self._catalog is None:
            return None
        series = find_billed_series(self._catalog, data.bills)
        return None if series is None else find_tariff(self._catalog, series, day)


def _latest_taxed_bill(
    data: EnelSpInstallationData,
) -> tuple[EnelSpBill, EnelSpBillComposition, EnelSpTaxRates] | None:
    """Retorna a conta mais recente da qual as alíquotas podem ser deduzidas."""
    for bill in reversed(data.bills):
        composition = _composition_of(bill, data)
        if composition is None:
            continue
        tax_rates = deduce_tax_rates(bill, composition)
        if tax_rates is not None:
            return bill, composition, tax_rates
    return None


def _composition_of(
    bill: EnelSpBill, data: EnelSpInstallationData
) -> EnelSpBillComposition | None:
    """Retorna a composição do valor da conta, se o portal a discriminou."""
    return next(
        (
            composition
            for composition in data.compositions
            if (composition.year, composition.month) == (bill.year, bill.month)
        ),
        None,
    )


def _billed_rate(data: EnelSpInstallationData) -> float | None:
    """Retorna a tarifa efetiva, sem tributos, da conta mais recente com consumo."""
    for bill in reversed(data.bills):
        if (
            bill.consumption is not None
            and bill.energy_amount is not None
            and bill.consumption > 0
            and bill.energy_amount > 0
        ):
            return bill.energy_amount / bill.consumption
    return None
