"""Dedução das alíquotas a partir de uma conta."""

from typing import TYPE_CHECKING

from ..models import EnelSpTaxRates

if TYPE_CHECKING:
    from ..models import EnelSpBill, EnelSpBillComposition

_WHOLE_PERCENT = 100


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
    supply_amount = composition.supply_amount
    if (
        supply_amount is None
        or composition.taxes is None
        or bill.icms is None
        or bill.icms_rate is None
    ):
        return None
    base_without_icms = supply_amount - bill.icms
    pis_cofins_amount = composition.taxes - bill.icms
    if (
        not 0 <= pis_cofins_amount < base_without_icms
        or not 0 <= bill.icms_rate < _WHOLE_PERCENT
    ):
        return None
    return EnelSpTaxRates(
        icms=bill.icms_rate / _WHOLE_PERCENT,
        pis_cofins=pis_cofins_amount / base_without_icms,
    )
