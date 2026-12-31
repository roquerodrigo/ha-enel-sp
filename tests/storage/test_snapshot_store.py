import json
from dataclasses import replace

from homeassistant.helpers.storage import _FileStoreIO

from custom_components.enel_sp.const import DOMAIN
from custom_components.enel_sp.storage.snapshot_store import (
    STORAGE_VERSION,
    EnelSpSnapshotStore,
)

from ..conftest import ACTIVE_INSTALLATION


async def test_load_returns_none_without_a_saved_payload(hass):
    assert await EnelSpSnapshotStore(hass, "eid").async_load() is None


async def test_saved_payload_round_trips(hass, sample_payload):
    await EnelSpSnapshotStore(hass, "eid").async_save(sample_payload)

    assert await EnelSpSnapshotStore(hass, "eid").async_load() == sample_payload


async def test_bill_without_dates_round_trips(hass, sample_payload):
    data = sample_payload.installations[ACTIVE_INSTALLATION.number]
    payload = replace(
        sample_payload,
        installations={
            ACTIVE_INSTALLATION.number: replace(
                data, bills=(replace(data.bills[0], due_date=None, processed_on=None),)
            )
        },
    )
    await EnelSpSnapshotStore(hass, "eid").async_save(payload)

    assert await EnelSpSnapshotStore(hass, "eid").async_load() == payload


async def test_payload_without_query_time_round_trips(hass, sample_payload):
    payload = replace(sample_payload, fetched_at=None)
    await EnelSpSnapshotStore(hass, "eid").async_save(payload)

    assert await EnelSpSnapshotStore(hass, "eid").async_load() == payload


async def test_payload_saved_before_the_query_time_is_restored(
    hass, hass_storage, sample_payload
):
    await EnelSpSnapshotStore(hass, "eid").async_save(sample_payload)
    del hass_storage[f"{DOMAIN}.eid"]["data"]["fetched_at"]
    restored = await EnelSpSnapshotStore(hass, "eid").async_load()

    assert restored == replace(sample_payload, fetched_at=None)


async def test_payload_saved_before_the_processing_date_is_restored(
    hass, hass_storage, sample_payload
):
    await EnelSpSnapshotStore(hass, "eid").async_save(sample_payload)
    [saved] = hass_storage[f"{DOMAIN}.eid"]["data"]["installations"]
    for bill in saved["bills"]:
        del bill["processed_on"]

    restored = await EnelSpSnapshotStore(hass, "eid").async_load()

    bills = restored.installations[ACTIVE_INSTALLATION.number].bills

    assert [bill.processed_on for bill in bills] == [None] * len(bills)
    assert bills[-1].amount == 290.70


async def test_payload_is_saved_per_entry(hass, hass_storage, sample_payload):
    await EnelSpSnapshotStore(hass, "eid").async_save(sample_payload)

    assert f"{DOMAIN}.eid" in hass_storage
    assert await EnelSpSnapshotStore(hass, "other").async_load() is None


async def test_unreadable_payload_is_ignored(hass, hass_storage, caplog):
    hass_storage[f"{DOMAIN}.eid"] = {
        "version": STORAGE_VERSION,
        "key": f"{DOMAIN}.eid",
        "data": {"account": {}},
    }

    assert await EnelSpSnapshotStore(hass, "eid").async_load() is None
    assert "Failed to restore the saved portal data" in caplog.text


async def test_remove_deletes_the_saved_payload(hass, hass_storage, sample_payload):
    store = EnelSpSnapshotStore(hass, "eid")
    await store.async_save(sample_payload)
    await store.async_remove()

    assert f"{DOMAIN}.eid" not in hass_storage


async def test_missing_values_round_trip(hass, sample_payload):
    data = sample_payload.installations[ACTIVE_INSTALLATION.number]
    payload = replace(
        sample_payload,
        installations={
            ACTIVE_INSTALLATION.number: replace(
                data, bills=(replace(data.bills[0], meter_reading=None, days=None),)
            )
        },
    )
    await EnelSpSnapshotStore(hass, "eid").async_save(payload)

    assert await EnelSpSnapshotStore(hass, "eid").async_load() == payload


async def test_a_file_readable_by_others_is_read_and_becomes_private(
    hass, tmp_path, monkeypatch, sample_payload
):
    monkeypatch.setattr("homeassistant.helpers.storage._FileStoreIO", _FileStoreIO)
    monkeypatch.setattr(hass.config, "config_dir", str(tmp_path))
    store = EnelSpSnapshotStore(hass, "eid")
    await store.async_save(sample_payload)
    file = tmp_path / ".storage" / f"{DOMAIN}.eid"
    file.chmod(0o644)

    restored = await EnelSpSnapshotStore(hass, "eid").async_load()

    assert restored == sample_payload

    await EnelSpSnapshotStore(hass, "eid").async_save(restored)

    assert file.stat().st_mode & 0o777 == 0o600
    assert json.loads(file.read_text())["version"] == 1


async def test_an_unknown_flag_is_saved_as_before(hass, hass_storage, sample_payload):
    payload = replace(
        sample_payload, account=replace(sample_payload.account, tariff_flag=None)
    )
    await EnelSpSnapshotStore(hass, "eid").async_save(payload)
    account = hass_storage[f"{DOMAIN}.eid"]["data"]["account"]

    assert account["tariff_flag"] == "unknown"
    assert await EnelSpSnapshotStore(hass, "eid").async_load() == payload
