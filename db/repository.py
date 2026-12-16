import asyncio
import sqlite3
from datetime import date

import aiosqlite

from db.models import BookingView, Master, Service
from db.schema import SCHEMA
from db.seed import seed_if_empty


class SlotTakenError(Exception):
    """The requested slot is already booked."""


_BOOKING_SELECT = """
SELECT b.id AS id,
       b.client_id AS client_id,
       b.client_name AS client_name,
       b.client_phone AS client_phone,
       b.service_id AS service_id,
       s.name AS service_name,
       b.master_id AS master_id,
       m.name AS master_name,
       b.slot_date AS slot_date,
       b.start_min AS start_min,
       b.end_min AS end_min,
       b.price_pln AS price_pln,
       b.status AS status,
       b.reminder_sent AS reminder_sent,
       b.created_at AS created_at
FROM bookings b
JOIN services s ON s.id = b.service_id
JOIN masters m ON m.id = b.master_id
"""


def _service_from_row(row: aiosqlite.Row) -> Service:
    return Service(
        id=int(row["id"]),
        name=row["name"],
        duration_min=int(row["duration_min"]),
        price_pln=int(row["price_pln"]),
    )


def _master_from_row(row: aiosqlite.Row) -> Master:
    return Master(id=int(row["id"]), name=row["name"], role=row["role"])


def _booking_from_row(row: aiosqlite.Row) -> BookingView:
    return BookingView(
        id=int(row["id"]),
        client_id=int(row["client_id"]),
        client_name=row["client_name"],
        client_phone=row["client_phone"],
        service_id=int(row["service_id"]),
        service_name=row["service_name"],
        master_id=int(row["master_id"]),
        master_name=row["master_name"],
        slot_date=row["slot_date"],
        start_min=int(row["start_min"]),
        end_min=int(row["end_min"]),
        price_pln=int(row["price_pln"]),
        status=row["status"],
        reminder_sent=bool(row["reminder_sent"]),
        created_at=row["created_at"],
    )


class Repository:
    def __init__(self, conn: aiosqlite.Connection) -> None:
        self._conn = conn
        self._write_lock = asyncio.Lock()

    @classmethod
    async def connect(cls, db_path: str) -> "Repository":
        conn = await aiosqlite.connect(db_path)
        conn.row_factory = aiosqlite.Row
        await conn.execute("PRAGMA foreign_keys = ON")
        if db_path != ":memory:":
            async with conn.execute("PRAGMA journal_mode = WAL") as cursor:
                await cursor.fetchone()
        await conn.executescript(SCHEMA)
        await conn.commit()
        return cls(conn)

    async def close(self) -> None:
        await self._conn.close()

    async def seed_demo_data(self) -> bool:
        async with self._write_lock:
            return await seed_if_empty(self._conn)

    async def _fetch(self, sql: str, params: tuple = ()) -> list[aiosqlite.Row]:
        async with self._conn.execute(sql, params) as cursor:
            return list(await cursor.fetchall())

    async def list_services(self) -> list[Service]:
        rows = await self._fetch(
            "SELECT id, name, duration_min, price_pln "
            "FROM services WHERE is_active = 1 ORDER BY id"
        )
        return [_service_from_row(row) for row in rows]

    async def get_service(self, service_id: int) -> Service | None:
        rows = await self._fetch(
            "SELECT id, name, duration_min, price_pln "
            "FROM services WHERE id = ? AND is_active = 1",
            (service_id,),
        )
        return _service_from_row(rows[0]) if rows else None

    async def list_masters(self, service_id: int) -> list[Master]:
        rows = await self._fetch(
            "SELECT m.id AS id, m.name AS name, m.role AS role "
            "FROM masters m "
            "JOIN master_services ms ON ms.master_id = m.id "
            "WHERE ms.service_id = ? AND m.is_active = 1 "
            "ORDER BY m.id",
            (service_id,),
        )
        return [_master_from_row(row) for row in rows]

    async def get_master(self, master_id: int) -> Master | None:
        rows = await self._fetch(
            "SELECT id, name, role FROM masters WHERE id = ? AND is_active = 1",
            (master_id,),
        )
        return _master_from_row(rows[0]) if rows else None

    async def master_offers_service(self, master_id: int, service_id: int) -> bool:
        rows = await self._fetch(
            "SELECT 1 FROM master_services "
            "WHERE master_id = ? AND service_id = ? LIMIT 1",
            (master_id, service_id),
        )
        return bool(rows)

    async def list_working_hours(self, master_id: int) -> dict[int, tuple[int, int]]:
        rows = await self._fetch(
            "SELECT weekday, start_min, end_min FROM working_hours "
            "WHERE master_id = ?",
            (master_id,),
        )
        return {
            int(row["weekday"]): (int(row["start_min"]), int(row["end_min"]))
            for row in rows
        }

    async def list_busy(self, master_id: int, slot_date: str) -> list[tuple[int, int]]:
        rows = await self._fetch(
            "SELECT start_min, end_min FROM bookings "
            "WHERE master_id = ? AND slot_date = ? AND status = 'confirmed'",
            (master_id, slot_date),
        )
        return [(int(row["start_min"]), int(row["end_min"])) for row in rows]

    async def _has_overlap(
        self, master_id: int, slot_date: str, start_min: int, end_min: int
    ) -> bool:
        rows = await self._fetch(
            "SELECT 1 FROM bookings "
            "WHERE master_id = ? AND slot_date = ? AND status = 'confirmed' "
            "AND start_min < ? AND end_min > ? LIMIT 1",
            (master_id, slot_date, end_min, start_min),
        )
        return bool(rows)

    async def create_booking(
        self,
        *,
        client_id: int,
        client_name: str,
        client_phone: str,
        service_id: int,
        master_id: int,
        slot_date: str,
        start_min: int,
    ) -> BookingView:
        async with self._write_lock:
            service = await self.get_service(service_id)
            if service is None:
                raise ValueError("service not found")
            master = await self.get_master(master_id)
            if master is None or not await self.master_offers_service(
                master_id, service_id
            ):
                raise ValueError("master does not offer this service")
            try:
                day = date.fromisoformat(slot_date)
            except ValueError as exc:
                raise ValueError("invalid slot date") from exc
            hours = await self.list_working_hours(master_id)
            window = hours.get(day.weekday())
            if window is None:
                raise ValueError("master does not work on this day")
            work_start, work_end = window
            end_min = start_min + service.duration_min
            if start_min < work_start or end_min > work_end:
                raise ValueError("slot is outside working hours")
            if await self._has_overlap(master_id, slot_date, start_min, end_min):
                raise SlotTakenError("slot already booked")
            try:
                cursor = await self._conn.execute(
                    """
                    INSERT INTO bookings (
                        client_id, client_name, client_phone,
                        service_id, master_id, slot_date,
                        start_min, end_min, price_pln, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'confirmed')
                    """,
                    (
                        client_id,
                        client_name,
                        client_phone,
                        service_id,
                        master_id,
                        slot_date,
                        int(start_min),
                        int(end_min),
                        service.price_pln,
                    ),
                )
                booking_id = int(cursor.lastrowid)
                await cursor.close()
                await self._conn.commit()
            except sqlite3.IntegrityError as exc:
                await self._conn.rollback()
                raise SlotTakenError("slot already booked") from exc
            booking = await self.get_booking(booking_id)
            if booking is None:
                raise RuntimeError("booking was not persisted")
            return booking

    async def get_booking(self, booking_id: int) -> BookingView | None:
        rows = await self._fetch(
            f"{_BOOKING_SELECT} WHERE b.id = ?",
            (booking_id,),
        )
        return _booking_from_row(rows[0]) if rows else None

    async def cancel_booking(self, booking_id: int) -> BookingView | None:
        async with self._write_lock:
            cursor = await self._conn.execute(
                "UPDATE bookings SET status = 'cancelled' "
                "WHERE id = ? AND status = 'confirmed'",
                (booking_id,),
            )
            changed = cursor.rowcount
            await cursor.close()
            await self._conn.commit()
            if changed == 0:
                return None
            return await self.get_booking(booking_id)

    async def list_client_upcoming(
        self, client_id: int, from_date: str, limit: int = 10
    ) -> list[BookingView]:
        rows = await self._fetch(
            f"{_BOOKING_SELECT} "
            "WHERE b.client_id = ? AND b.status = 'confirmed' AND b.slot_date >= ? "
            "ORDER BY b.slot_date, b.start_min LIMIT ?",
            (client_id, from_date, limit),
        )
        return [_booking_from_row(row) for row in rows]

    async def list_confirmed_for_dates(
        self, dates: list[str]
    ) -> list[BookingView]:
        if not dates:
            return []
        placeholders = ", ".join("?" for _ in dates)
        rows = await self._fetch(
            f"{_BOOKING_SELECT} "
            f"WHERE b.status = 'confirmed' AND b.reminder_sent = 0 "
            f"AND b.slot_date IN ({placeholders}) "
            "ORDER BY b.slot_date, b.start_min",
            tuple(dates),
        )
        return [_booking_from_row(row) for row in rows]

    async def mark_reminder_sent(self, booking_id: int) -> None:
        await self._conn.execute(
            "UPDATE bookings SET reminder_sent = 1 WHERE id = ?",
            (booking_id,),
        )
        await self._conn.commit()
