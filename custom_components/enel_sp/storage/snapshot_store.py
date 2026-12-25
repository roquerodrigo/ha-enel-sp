"""Último payload do portal guardado em disco, para o setup não esperar pelo portal."""

from typing import TYPE_CHECKING

from homeassistant.helpers.storage import Store

from ..const import DOMAIN, LOGGER
from .snapshot import read_payload, write_payload

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from ..models import EnelSpPayload
    from .snapshot import EnelSpStoredPayload

STORAGE_VERSION = 1


class EnelSpSnapshotStore:
    """
    Guarda o último payload que o portal entregou para uma config entry.

    O portal leva mais de dez segundos para responder ao login e às consultas, e as
    contas só mudam uma vez por mês; com o payload salvo, o setup cria as entidades na
    hora e o portal é consultado em segundo plano. O arquivo é privado porque traz o
    nome e o endereço do cliente.
    """

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        """Inicializa."""
        self._store: Store[EnelSpStoredPayload] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}", private=True
        )

    async def async_load(self) -> EnelSpPayload | None:
        """Retorna o payload salvo, ou None se não houver um legível."""
        stored = await self._store.async_load()
        if stored is None:
            return None
        try:
            return read_payload(stored)
        except (KeyError, TypeError, ValueError) as exception:
            LOGGER.warning("Failed to restore the saved portal data: %s", exception)
            return None

    async def async_save(self, payload: EnelSpPayload) -> None:
        """Substitui o payload salvo."""
        await self._store.async_save(write_payload(payload))

    async def async_remove(self) -> None:
        """Apaga o payload salvo."""
        await self._store.async_remove()
