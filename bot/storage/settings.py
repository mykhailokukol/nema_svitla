from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

import aiosqlite


class ScheduleStyle(StrEnum):
    """How a user sees schedules: in the group card and in "schedule changed" notifications."""

    TEXT = "text"  # a list of time ranges, "🔴 09:30–11:00"
    CLOCK = "clock"  # a picture of a 24-hour watch face per day, outages colored in
    CLOCK12 = "clock12"  # the same with two 12-hour watch faces per day, 00-12 and 12-24

    @property
    def dial_hours(self) -> int | None:
        """Hours one dial of the picture shows (bot.dial), or None when there is no picture."""
        return {ScheduleStyle.CLOCK: 24, ScheduleStyle.CLOCK12: 12}.get(self)


@dataclass(frozen=True)
class UserSettings:
    """A user's preferences, the same in every chat and for every group they follow."""

    style: ScheduleStyle = ScheduleStyle.TEXT
    announcements: bool = True  # add DTEK's current announcement to notifications and cards


class SettingsStorage(Protocol):
    async def get(self, user_id: int) -> UserSettings: ...

    async def set(self, user_id: int, settings: UserSettings) -> None: ...


class SqliteSettingsStorage:
    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    async def get(self, user_id: int) -> UserSettings:
        async with self._db.execute(
            "SELECT style, announcements FROM user_settings WHERE user_id = ?", (user_id,)
        ) as cursor:
            row = await cursor.fetchone()
        if row is None:
            return UserSettings()
        style, announcements = row
        try:
            return UserSettings(ScheduleStyle(style), bool(announcements))
        except ValueError:  # style was removed from the bot since it was saved
            return UserSettings(announcements=bool(announcements))

    async def set(self, user_id: int, settings: UserSettings) -> None:
        await self._db.execute(
            "INSERT INTO user_settings (user_id, style, announcements) VALUES (?, ?, ?)"
            " ON CONFLICT(user_id) DO UPDATE"
            " SET style = excluded.style, announcements = excluded.announcements",
            (user_id, settings.style.value, int(settings.announcements)),
        )
        await self._db.commit()
