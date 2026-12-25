"""Cliente dos dados abertos da ANEEL: tarifas homologadas e bandeiras tarifárias."""

import asyncio
import json
from http import HTTPStatus
from typing import TYPE_CHECKING

import aiohttp

from ..api import EnelSpApiClientCommunicationError, EnelSpApiClientError
from ..const import (
    ANEEL_BANDEIRA_TARIFARIA_RESOURCE_ID,
    ANEEL_DATASTORE_URL,
    ANEEL_TARIFFS_RESOURCE_ID,
    ENEL_SP_CNPJ,
)
from ..models import EnelSpTariffCatalog
from .parsers import (
    parse_bandeira_tarifaria_surcharges,
    parse_records,
    parse_tariffs,
)

if TYPE_CHECKING:
    from ..models import JsonObject, JsonValue

REQUEST_TIMEOUT_SECONDS = 60
_TARIFF_RECORDS_LIMIT = 200
_BANDEIRA_TARIFARIA_RECORDS_LIMIT = 24
_TARIFF_FILTERS: JsonObject = {
    "NumCNPJDistribuidora": ENEL_SP_CNPJ,
    "DscBaseTarifaria": "Tarifa de Aplicação",
    "DscModalidadeTarifaria": "Convencional",
    "DscDetalhe": "Não se aplica",
    "DscUnidadeTerciaria": "MWh",
    "DscSubGrupo": ["B1", "B2", "B3"],
}


class EnelSpAneelApiClient:
    """
    Cliente da API CKAN do portal de dados abertos da ANEEL.

    As tarifas vêm já filtradas para a Enel São Paulo, na modalidade convencional das
    classes de baixa tensão; os adicionais de bandeira valem para todo o país.
    """

    def __init__(self, session: aiohttp.ClientSession) -> None:
        """Inicializa."""
        self._session = session

    async def async_get_catalog(self) -> EnelSpTariffCatalog:
        """Retorna as tarifas homologadas e as bandeiras mais recentes."""
        tariff_records = await self._async_search(
            what="the ANEEL tariffs",
            resource_id=ANEEL_TARIFFS_RESOURCE_ID,
            filters=_TARIFF_FILTERS,
            sort="DatInicioVigencia desc",
            limit=_TARIFF_RECORDS_LIMIT,
        )
        bandeira_tarifaria_records = await self._async_search(
            what="the ANEEL bandeiras tarifárias",
            resource_id=ANEEL_BANDEIRA_TARIFARIA_RESOURCE_ID,
            filters={},
            sort="DatCompetencia desc",
            limit=_BANDEIRA_TARIFARIA_RECORDS_LIMIT,
        )
        return EnelSpTariffCatalog(
            tariffs=parse_tariffs(tariff_records),
            bandeira_tarifaria_surcharges=parse_bandeira_tarifaria_surcharges(
                bandeira_tarifaria_records
            ),
        )

    async def _async_search(
        self,
        *,
        what: str,
        resource_id: str,
        filters: JsonObject,
        sort: str,
        limit: int,
    ) -> JsonValue:
        """Consulta um conjunto de dados e retorna os registros da primeira página."""
        params = {
            "resource_id": resource_id,
            "filters": json.dumps(filters, ensure_ascii=False),
            "sort": sort,
            "limit": str(limit),
        }
        try:
            async with (
                asyncio.timeout(REQUEST_TIMEOUT_SECONDS),
                self._session.get(ANEEL_DATASTORE_URL, params=params) as response,
            ):
                if response.status >= HTTPStatus.BAD_REQUEST:
                    msg = f"Failed to fetch {what}: HTTP {response.status}"
                    raise EnelSpApiClientCommunicationError(msg)
                text = await response.text()
        except TimeoutError:
            msg = f"Failed to fetch {what}: no answer in {REQUEST_TIMEOUT_SECONDS} s"
            raise EnelSpApiClientCommunicationError(msg) from None
        except (aiohttp.ClientError, OSError) as exception:
            msg = f"Failed to fetch {what}: {type(exception).__name__}"
            raise EnelSpApiClientCommunicationError(msg) from exception
        except ValueError:
            msg = f"Failed to fetch {what}: the answer is not readable"
            raise EnelSpApiClientError(msg) from None
        return parse_records(text, what)
