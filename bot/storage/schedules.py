from datetime import date

import aiosqlite

from bot.dtek.models import Schedules, Slot


class SqliteScheduleStorage:
    """Last schedules and announcement seen on the DTEK site.

    Implements services.outages.ScheduleStorage.
    """

    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    async def load_all(self) -> Schedules:
        schedules: Schedules = {}
        async with self._db.execute("SELECT outage_group, day, slots FROM schedules") as cursor:
            async for group, day, slots in cursor:
                schedules.setdefault(group, {})[date.fromisoformat(day)] = tuple(
                    Slot(value) for value in slots.split(",")
                )
        return schedules

    async def save_all(self, schedules: Schedules) -> None:
        """Replace everything: days DTEK no longer shows are dropped."""
        await self._db.execute("DELETE FROM schedules")
        await self._db.executemany(
            "INSERT INTO schedules (outage_group, day, slots) VALUES (?, ?, ?)",
            [
                (group, day.isoformat(), ",".join(slots))
                for group, days in schedules.items()
                for day, slots in days.items()
            ],
        )
        await self._db.commit()

    async def load_announcement(self) -> str:
        async with self._db.execute("SELECT text FROM announcement WHERE id = 1") as cursor:
            row = await cursor.fetchone()
        return row[0] if row else ""

    async def save_announcement(self, text: str) -> None:
        await self._db.execute(
            "INSERT INTO announcement (id, text) VALUES (1, ?)"
            " ON CONFLICT(id) DO UPDATE SET text = excluded.text",
            (text,),
        )
        await self._db.commit()
