import aiosqlite

SERVICES = (
    ("Strzyżenie męskie", 45, 80),
    ("Broda", 30, 50),
    ("Strzyżenie i broda", 75, 120),
    ("Koloryzacja", 120, 220),
)

MASTERS = (
    ("Tomek", "barber"),
    ("Ola", "barberka i kolorystka"),
)

# Python weekday numbers: Monday = 0 ... Sunday = 6.
HOURS = {
    "Tomek": (
        (0, 600, 1140),
        (1, 600, 1140),
        (2, 600, 1140),
        (3, 600, 1140),
        (4, 600, 1140),
        (5, 600, 900),
    ),
    "Ola": (
        (1, 660, 1200),
        (2, 660, 1200),
        (3, 660, 1200),
        (4, 660, 1200),
        (5, 660, 1200),
    ),
}

MASTER_SERVICES = {
    "Tomek": ("Strzyżenie męskie", "Broda", "Strzyżenie i broda"),
    "Ola": ("Strzyżenie męskie", "Strzyżenie i broda", "Koloryzacja"),
}


async def seed_if_empty(conn: aiosqlite.Connection) -> bool:
    async with conn.execute("SELECT COUNT(*) FROM services") as cursor:
        row = await cursor.fetchone()
    if row is not None and int(row[0]) > 0:
        return False

    service_ids: dict[str, int] = {}
    for name, duration_min, price_pln in SERVICES:
        cursor = await conn.execute(
            "INSERT INTO services (name, duration_min, price_pln) VALUES (?, ?, ?)",
            (name, duration_min, price_pln),
        )
        service_ids[name] = int(cursor.lastrowid)
        await cursor.close()

    master_ids: dict[str, int] = {}
    for name, role in MASTERS:
        cursor = await conn.execute(
            "INSERT INTO masters (name, role) VALUES (?, ?)",
            (name, role),
        )
        master_ids[name] = int(cursor.lastrowid)
        await cursor.close()

    for master_name, service_names in MASTER_SERVICES.items():
        for service_name in service_names:
            await conn.execute(
                "INSERT INTO master_services (master_id, service_id) VALUES (?, ?)",
                (master_ids[master_name], service_ids[service_name]),
            )

    for master_name, windows in HOURS.items():
        for weekday, start_min, end_min in windows:
            await conn.execute(
                "INSERT INTO working_hours (master_id, weekday, start_min, end_min) VALUES (?, ?, ?, ?)",
                (master_ids[master_name], weekday, start_min, end_min),
            )

    await conn.commit()
    return True
