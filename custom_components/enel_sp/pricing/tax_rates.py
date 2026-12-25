"""Dedução das alíquotas a partir de uma conta."""

from typing import TYPE_CHECKING

from ..models import EnelSpTaxRates

if TYPE_CHECKING:
    from ..models import EnelSpBill, EnelSpBillComposition


def deduce_tax_rates(
    bill: EnelSpBill, composition: EnelSpBillComposition
) -> EnelSpTaxRates | None:
    """
    Deduz as alíquotas de uma conta, ou None quando ela não permite.

    O ICMS incide sobre o valor do fornecimento com todos os tributos, e o PIS e a
    COFINS sobre esse mesmo valor sem o ICMS. A conta informa a alíquota de ICMS, mas
    o PIS e a COFINS mudam todo mês e só aparecem somados aos demais tributos;
    descontar o ICMS dos tributos e da base recupera a alíquota deles.
    """
    base_without_icms = composition.supply_amount - bill.icms
    pis_cofins_amount = composition.taxes - bill.icms
    if base_without_icms <= 0 or pis_cofins_amount < 0:
        return None
    return EnelSpTaxRates(
        icms=bill.icms_rate / 100,
        pis_cofins=pis_cofins_amount / base_without_icms,
    )
