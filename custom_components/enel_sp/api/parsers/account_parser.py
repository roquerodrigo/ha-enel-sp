"""Parser do cadastro do cliente."""

from typing import TYPE_CHECKING

from ...models import EnelSpAccount, EnelSpInstallation, EnelSpTariffFlag
from .json_values import read_text
from .rows import parse_rows

if TYPE_CHECKING:
    from ...models import JsonObject

_TARIFF_FLAG_BY_PORTAL_CODE = {
    "VERDE": EnelSpTariffFlag.GREEN,
    "AMARELA": EnelSpTariffFlag.YELLOW,
    "VERMELHA": EnelSpTariffFlag.RED_LEVEL_1,
    "VERMELHA1": EnelSpTariffFlag.RED_LEVEL_1,
    "VERMELHA2": EnelSpTariffFlag.RED_LEVEL_2,
}


def parse_account(enel_id: str, body: JsonObject) -> EnelSpAccount:
    """Monta a conta a partir da resposta do ``getloginv2``."""
    names = (read_text(body.get(key)) for key in ("E_NOME", "E_SOBRENOME"))
    return EnelSpAccount(
        enel_id=enel_id,
        name=" ".join(name for name in names if name),
        tariff_flag=_TARIFF_FLAG_BY_PORTAL_CODE.get(
            read_text(body.get("E_BANDEIRA")).upper(), EnelSpTariffFlag.UNKNOWN
        ),
        installations=tuple(
            parse_rows(
                body.get("ET_INST"),
                _parse_installation,
                key="ANLAGE",
                what="the account",
            )
        ),
    )


def _parse_installation(row: JsonObject) -> EnelSpInstallation | None:
    """Monta uma instalação, ou None quando a linha não tem o número dela."""
    number = read_text(row.get("ANLAGE"))
    if not number:
        return None
    return EnelSpInstallation(
        number=number,
        nickname=read_text(row.get("APELIDO")),
        address=read_text(row.get("ENDERECO")),
        partner=read_text(row.get("PARTNER")),
        contract=read_text(row.get("VERTRAG")),
        contract_account=read_text(row.get("VKONT")),
        voltage_level=read_text(row.get("NIVEL_TENSAO")),
        meter_serial=read_text(row.get("SERIE")).lstrip("0"),
        move_in=read_text(row.get("EINZDAT")),
        move_out=read_text(row.get("AUSZDAT")),
    )
