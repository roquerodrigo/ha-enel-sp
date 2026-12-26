from homeassistant.helpers.storage import _FileStoreIO

from custom_components.enel_sp.const import DOMAIN
from custom_components.enel_sp.models import EnelSpTokens
from custom_components.enel_sp.storage.token_store import (
    STORAGE_VERSION,
    EnelSpTokenStore,
)

TOKENS = EnelSpTokens(
    enel_id="6f1a2b3c-0000-4000-8000-000000000000",
    refresh_token="refresh-1",
    services_token="a.b.c",
    services_token_expires_at=1_800_000_000.0,
)


async def test_load_returns_none_without_saved_tokens(hass):
    assert await EnelSpTokenStore(hass, "eid").async_load() is None


async def test_saved_tokens_round_trip(hass):
    await EnelSpTokenStore(hass, "eid").async_save(TOKENS)
    assert await EnelSpTokenStore(hass, "eid").async_load() == TOKENS


async def test_tokens_are_saved_per_entry(hass, hass_storage):
    await EnelSpTokenStore(hass, "eid").async_save(TOKENS)
    assert f"{DOMAIN}.eid.tokens" in hass_storage
    assert await EnelSpTokenStore(hass, "other").async_load() is None


async def test_unreadable_tokens_are_ignored(hass, hass_storage, caplog):
    hass_storage[f"{DOMAIN}.eid.tokens"] = {
        "version": STORAGE_VERSION,
        "key": f"{DOMAIN}.eid.tokens",
        "data": {"access": "x"},
    }
    assert await EnelSpTokenStore(hass, "eid").async_load() is None
    assert "Failed to restore the saved session" in caplog.text


async def test_remove_deletes_the_saved_tokens(hass, hass_storage):
    store = EnelSpTokenStore(hass, "eid")
    await store.async_save(TOKENS)
    await store.async_remove()
    assert f"{DOMAIN}.eid.tokens" not in hass_storage


async def test_the_file_is_private(hass, tmp_path, monkeypatch):
    monkeypatch.setattr("homeassistant.helpers.storage._FileStoreIO", _FileStoreIO)
    monkeypatch.setattr(hass.config, "config_dir", str(tmp_path))
    await EnelSpTokenStore(hass, "eid").async_save(TOKENS)
    file = tmp_path / ".storage" / f"{DOMAIN}.eid.tokens"
    assert file.stat().st_mode & 0o777 == 0o600
    assert await EnelSpTokenStore(hass, "eid").async_load() == TOKENS
