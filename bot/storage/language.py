from typing import Protocol

import aiosqlite

from bot.i18n import Locale, resolve_locale


class LanguageStorage(Protocol):
    async def get(self, user_id: int) -> Locale | None: ...

    async def set(self, user_id: int, locale: Locale) -> None: ...


async def user_locale(storage: LanguageStorage, user_id: int, language_code: str | None) -> Locale:
    """The language saved via /language, else the user's Telegram language, else the default."""
    return await storage.get(user_id) or resolve_locale(language_code)


class SqliteLanguageStorage:
    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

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
