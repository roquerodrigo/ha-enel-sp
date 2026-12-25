"""Tokens da sessão com a Enel guardados em disco, para evitar logins com a senha."""

from dataclasses import asdict
from typing import TYPE_CHECKING, cast

from homeassistant.helpers.storage import Store

from ..const import DOMAIN, LOGGER
from ..models import EnelSpTokens

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .stored_tokens import EnelSpStoredTokens

STORAGE_VERSION = 1


class EnelSpTokenStore:
    """
    Guarda os tokens da sessão de uma config entry.

    O ``refresh_token`` gira a cada uso e o anterior deixa de valer, então os tokens
    são gravados a cada troca. Com eles, um reinício retoma a sessão sem enviar a
    senha, e a integração continua funcionando mesmo se o login com a senha for
    barrado, enquanto a cadeia de ``refresh_token`` não se romper.
    """

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        """Inicializa."""
        self._store: Store[EnelSpStoredTokens] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.tokens", private=True
        )

    async def async_load(self) -> EnelSpTokens | None:
        """Retorna os tokens salvos, ou None se não houver tokens legíveis."""
        stored = await self._store.async_load()
        if stored is None:
            return None
        try:
            return EnelSpTokens(**stored)
        except TypeError as exception:
            LOGGER.warning("Failed to restore the saved session: %s", exception)
            return None

    async def async_save(self, tokens: EnelSpTokens) -> None:
        """Substitui os tokens salvos."""
        await self._store.async_save(cast("EnelSpStoredTokens", asdict(tokens)))

    async def async_remove(self) -> None:
        """Apaga os tokens salvos."""
        await self._store.async_remove()
