import asyncio
import sqlite3

import aiosqlite
import pytest

from db.repository import Repository, SlotTakenError
from db.schema import SCHEMA
from services.slots import available_slots, is_slot_free, iter_slots, overlaps

# 2026-01-05 is a Monday; Tomek works Mondays 10:00-19:00.
MONDAY = "2026-01-05"


def test_iter_slots_stops_before_closing():
    assert iter_slots(600, 780, 45) == [600, 645, 690, 735]


def test_iter_slots_rejects_invalid_input():
    with pytest.raises(ValueError):
        iter_slots(600, 600, 30)
    with pytest.raises(ValueError):
        iter_slots(600, 700, 0)


def test_overlaps_uses_half_open_intervals():
    assert overlaps(600, 660, 630, 690)
    assert not overlaps(600, 645, 645, 690)
    assert not overlaps(645, 690, 600, 645)


def test_is_slot_free_checks_the_whole_interval():
    busy = [(660, 690)]
    assert is_slot_free(600, 45, busy)
    assert not is_slot_free(630, 45, busy)
    assert not is_slot_free(660, 30, busy)
    assert is_slot_free(690, 30, busy)


def test_available_slots_blocks_other_durations():
    # A 30-minute booking at 10:30 blocks the 10:00 and 10:45 slots of a 45-minute service.
    busy = [(630, 660)]
    assert available_slots(600, 780, 45, busy) == [690, 735]


def test_available_slots_filters_past_slots_today():
    result = available_slots(600, 900, 30, [], min_start=700)
    assert result == list(range(720, 900, 30))


async def _prepared_repo():
    repo = await Repository.connect(":memory:")
    await repo.seed_demo_data()
    services = await repo.list_services()
    service = next(s for s in services if s.name == "Broda")
    masters = await repo.list_masters(service.id)
    master = next(m for m in masters if m.name == "Tomek")
    return repo, service, master


def test_second_booking_for_same_slot_is_rejected():
    async def scenario():
        repo, service, master = await _prepared_repo()
        first = await repo.create_booking(
            client_id=1,
            client_name="Anna Nowak",
            client_phone="+48501234567",
            service_id=service.id,
            master_id=master.id,
            slot_date=MONDAY,
            start_min=600,
        )
        assert first.id > 0
        with pytest.raises(SlotTakenError):
            await repo.create_booking(
                client_id=2,
                client_name="Jan Kowalski",
                client_phone="+48501234568",
                service_id=service.id,
                master_id=master.id,
                slot_date=MONDAY,
                start_min=600,
            )
        await repo.close()

    asyncio.run(scenario())


def test_overlapping_slot_with_other_duration_is_rejected():
    async def scenario():
        repo, service, master = await _prepared_repo()
        await repo.create_booking(
            client_id=1,
            client_name="Anna Nowak",
            client_phone="+48501234567",
            service_id=service.id,
            master_id=master.id,
            slot_date=MONDAY,
            start_min=600,
        )
        with pytest.raises(SlotTakenError):
            await repo.create_booking(
                client_id=2,
                client_name="Jan Kowalski",
                client_phone="+48501234568",
                service_id=service.id,
                master_id=master.id,
                slot_date=MONDAY,
                start_min=615,
            )
        await repo.close()

    asyncio.run(scenario())


def test_cancelled_booking_frees_the_slot():
    async def scenario():
        repo, service, master = await _prepared_repo()
        first = await repo.create_booking(
            client_id=1,
            client_name="Anna Nowak",
            client_phone="+48501234567",
            service_id=service.id,
            master_id=master.id,
            slot_date=MONDAY,
            start_min=600,
        )
        cancelled = await repo.cancel_booking(first.id)
        assert cancelled is not None
        assert cancelled.status == "cancelled"
        second = await repo.create_booking(
            client_id=2,
            client_name="Jan Kowalski",
            client_phone="+48501234568",
            service_id=service.id,
            master_id=master.id,
            slot_date=MONDAY,
            start_min=600,
        )
        assert second.id != first.id
        assert await repo.cancel_booking(first.id) is None
        await repo.close()

    asyncio.run(scenario())


def test_partial_unique_index_blocks_duplicate_confirmed_slot():
    async def scenario():
        conn = await aiosqlite.connect(":memory:")
        await conn.executescript(SCHEMA)
        sql = (
            "INSERT INTO bookings ("
            "client_id, client_name, client_phone, service_id, master_id, "
            "slot_date, start_min, end_min, price_pln"
            ") VALUES (1, 'A', '+48111111111', 1, 1, '2026-01-05', 600, 630, 50)"
        )
        await conn.execute(sql)
        with pytest.raises(sqlite3.IntegrityError):
            await conn.execute(sql)
        await conn.close()

    asyncio.run(scenario())
