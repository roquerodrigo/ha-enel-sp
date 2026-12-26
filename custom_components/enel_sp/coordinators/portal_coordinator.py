"""Coordinator que consulta as contas no portal."""

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING

from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from ..api import EnelSpApiClientAuthenticationError, EnelSpApiClientError
from ..const import DOMAIN, FAILURE_GRACE_PERIOD, LOGGER
from ..models import EnelSpInstallationData, EnelSpPayload
from ..statistics import EnelSpStatisticsImporter

if TYPE_CHECKING:
    from datetime import datetime, timedelta

    from homeassistant.core import HomeAssistant

    from ..api import EnelSpApiClient
    from ..models import EnelSpBillComposition, EnelSpConfigEntry, EnelSpInstallation
    from ..storage import EnelSpSnapshotStore


class EnelSpPortalCoordinator(DataUpdateCoordinator["EnelSpPayload"]):
    """Coordinator que busca a conta do cliente e as contas das suas instalações."""

    config_entry: EnelSpConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: EnelSpConfigEntry,
        client: EnelSpApiClient,
        snapshot_store: EnelSpSnapshotStore,
        scan_interval: timedelta,
    ) -> None:
        """Inicializa."""
        super().__init__(
            hass=hass,
            logger=LOGGER,
            name=DOMAIN,
            update_interval=scan_interval,
            # O preço da energia também muda com o dia, sem que o portal informe nada.
            always_update=True,
            config_entry=config_entry,
        )
        self._client = client
        self._snapshot_store = snapshot_store
        self._first_failure_at: datetime | None = None
        self._installation_failures: dict[str, datetime] = {}

    async def _async_update_data(self) -> EnelSpPayload:
        """Busca os dados no portal, absorvendo indisponibilidades na tolerância."""
        try:
            payload = await self._fetch_payload()
        except EnelSpApiClientAuthenticationError as exception:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN,
                translation_key="invalid_auth",
            ) from exception
        except EnelSpApiClientError as exception:
            return self._handle_failure(exception)

        self._first_failure_at = None
        previous: EnelSpPayload | None = self.data
        await EnelSpStatisticsImporter(self.hass).async_import(
            payload.installations, previous.installations if previous else {}
        )
        await self._snapshot_store.async_save(payload)
        return payload

    async def async_restore_or_first_refresh(self) -> None:
        """
        Restaura o último payload salvo e o atualiza em segundo plano.

        Sem payload salvo, faz a primeira atualização como de costume, levantando
        ``ConfigEntryNotReady`` se o portal falhar.
        """
        snapshot = await self._snapshot_store.async_load()
        if snapshot is None:
            await self.async_config_entry_first_refresh()
            return
        LOGGER.debug("Restored the saved portal data; refreshing in the background")
        self.async_set_updated_data(snapshot)
        self.config_entry.async_create_background_task(
            self.hass,
            self.async_refresh(),
            name=f"{DOMAIN} refresh after restoring the saved data",
        )

    async def _fetch_payload(self) -> EnelSpPayload:
        """
        Carrega a conta do cliente e as contas das instalações que ele mantém.

        A falha de uma instalação só atinge ela. Quando todas falham, a falha é do
        portal.
        """
        account = await self._client.async_get_account()
        active = account.active_installations
        results = await asyncio.gather(
            *(self._fetch_installation(installation) for installation in active),
            return_exceptions=True,
        )
        installations: dict[str, EnelSpInstallationData] = {}
        failures: dict[str, EnelSpApiClientError] = {}
        for installation, result in zip(active, results, strict=True):
            if isinstance(result, EnelSpInstallationData):
                installations[installation.number] = result
            elif isinstance(result, EnelSpApiClientError) and not isinstance(
                result, EnelSpApiClientAuthenticationError
            ):
                failures[installation.number] = result
            else:
                raise result

        now = dt_util.utcnow()
        self._installation_failures = {
            number: self._installation_failures.get(number, now) for number in failures
        }
        if failures and not installations:
            raise next(iter(failures.values()))
        for number, failure in failures.items():
            LOGGER.debug("Keeping the last known bills of an installation: %s", failure)
            last_known = self._last_known_installation(number)
            if (
                last_known is not None
                and now - self._installation_failures[number] < FAILURE_GRACE_PERIOD
            ):
                installations[number] = last_known
        return EnelSpPayload(
            account=account, installations=installations, fetched_at=now
        )

    async def _fetch_installation(
        self, installation: EnelSpInstallation
    ) -> EnelSpInstallationData:
        """
        Carrega as contas e a composição delas ao mesmo tempo.

        Uma falha espera a outra chamada terminar, em vez de deixá-la solta ou de
        cancelá-la: ela pode estar no meio da troca de um ``refresh_token``, que só
        serve uma vez.
        """
        bills, compositions = await asyncio.gather(
            self._client.async_get_bills(installation),
            self._fetch_compositions(installation),
            return_exceptions=True,
        )
        if isinstance(bills, BaseException):
            raise bills
        if isinstance(compositions, BaseException):
            raise compositions
        return EnelSpInstallationData(
            installation=installation, bills=bills, compositions=compositions
        )

    async def _fetch_compositions(
        self, installation: EnelSpInstallation
    ) -> tuple[EnelSpBillComposition, ...]:
        """
        Carrega a composição das contas, sem deixar uma falha dela derrubar as contas.

        A composição só serve para deduzir as alíquotas do preço da energia. Uma
        falha nela, mesmo de autenticação, não pode tornar as contas indisponíveis
        nem abrir uma reautenticação que as contas não pediram; a última composição
        conhecida continua valendo, porque ela só muda quando sai uma conta nova.
        """
        try:
            return await self._client.async_get_bill_compositions(installation)
        except EnelSpApiClientError as exception:
            LOGGER.debug("Keeping the last known bill composition: %s", exception)
        last_known = self._last_known_installation(installation.number)
        return last_known.compositions if last_known else ()

    def _last_known_installation(self, number: str) -> EnelSpInstallationData | None:
        """
        Retorna a instalação do payload anterior, com o instante em que foi obtida.

        Sem esse instante, a última consulta mostraria a hora em que só as outras
        instalações responderam.
        """
        previous: EnelSpPayload | None = self.data
        data = previous.installations.get(number) if previous is not None else None
        if previous is None or data is None:
            return None
        return replace(data, fetched_at=data.fetched_at or previous.fetched_at)

    def _handle_failure(self, exception: EnelSpApiClientError) -> EnelSpPayload:
        """
        Serve os últimos dados enquanto a indisponibilidade for menor que a tolerância.

        As contas só mudam uma vez por mês, então manter os últimos valores conhecidos
        durante uma indisponibilidade do portal não custa nada em precisão e mantém
        todas as entidades disponíveis para automações e histórico. Uma
        indisponibilidade real ainda aparece quando a janela se fecha, e erros de
        autenticação nunca chegam aqui, portanto a reautenticação é solicitada de
        imediato.
        """
        now = dt_util.utcnow()
        if self._first_failure_at is None:
            self._first_failure_at = now

        last_known_data: EnelSpPayload | None = self.data
        if (
            last_known_data is not None
            and now - self._first_failure_at < FAILURE_GRACE_PERIOD
        ):
            LOGGER.debug("Serving the last known portal data: %s", exception)
            return last_known_data

        raise UpdateFailed(
            translation_domain=DOMAIN,
            translation_key="update_failed",
            translation_placeholders={"error": str(exception)},
        ) from exception
