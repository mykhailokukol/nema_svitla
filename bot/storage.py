"""Persistence. Code depends on the `LanguageStorage` protocol, not on SQLite."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Protocol, Self

import aiosqlite

from bot.i18n import Locale

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id  INTEGER PRIMARY KEY,
    language TEXT NOT NULL
)
"""


class LanguageStorage(Protocol):
    async def get(self, user_id: int) -> Locale | None: ...

    async def set(self, user_id: int, locale: Locale) -> None: ...


class SqliteLanguageStorage:
    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    @classmethod
    @asynccontextmanager
    async def open(cls, path: Path) -> AsyncIterator[Self]:
        path.parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(path) as db:
            await db.execute(SCHEMA)
            await db.commit()
            yield cls(db)

    async def get(self, user_id: int) -> Locale | None:
        async with self._db.execute(
            "SELECT language FROM users WHERE user_id = ?", (user_id,)
        ) as cursor:
            row = await cursor.fetchone()
        if row is None:
            return None
        try:
            return Locale(row[0])
        except ValueError:  # language was removed from the bot since it was saved
            return None

    async def set(self, user_id: int, locale: Locale) -> None:
        await self._db.execute(
            "INSERT INTO users (user_id, language) VALUES (?, ?)"
            " ON CONFLICT(user_id) DO UPDATE SET language = excluded.language",
            (user_id, locale.value),
        )
        await self._db.commit()
