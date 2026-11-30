from dataclasses import astuple, dataclass
from typing import Protocol

import aiosqlite


@dataclass(frozen=True)
class Subscription:
    """A user following an outage group in a chat (their private chat or a group chat)."""

    chat_id: int
    user_id: int
    group: str
    full_name: str
    username: str | None = None
    language_code: str | None = None

    @property
    def is_private(self) -> bool:
        return self.chat_id == self.user_id  # Telegram private chat id == user id


class SubscriptionStorage(Protocol):
    async def save(self, subscription: Subscription) -> None: ...

    async def get(self, chat_id: int, user_id: int) -> Subscription | None: ...

    async def delete(self, chat_id: int, user_id: int) -> bool: ...

    async def delete_chat(self, chat_id: int) -> None: ...

    async def all(self) -> list[Subscription]: ...


COLUMNS = "chat_id, user_id, outage_group, full_name, username, language_code"


class SqliteSubscriptionStorage:
    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    async def save(self, subscription: Subscription) -> None:
        await self._db.execute(
            f"INSERT OR REPLACE INTO subscriptions ({COLUMNS}) VALUES (?, ?, ?, ?, ?, ?)",
            astuple(subscription),
        )
        await self._db.commit()

    async def get(self, chat_id: int, user_id: int) -> Subscription | None:
        async with self._db.execute(
            f"SELECT {COLUMNS} FROM subscriptions WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        ) as cursor:
            row = await cursor.fetchone()
        return Subscription(*row) if row else None

    async def delete(self, chat_id: int, user_id: int) -> bool:
        cursor = await self._db.execute(
            "DELETE FROM subscriptions WHERE chat_id = ? AND user_id = ?", (chat_id, user_id)
        )
        await self._db.commit()
        return cursor.rowcount > 0

    async def delete_chat(self, chat_id: int) -> None:
        await self._db.execute("DELETE FROM subscriptions WHERE chat_id = ?", (chat_id,))
        await self._db.commit()

    async def all(self) -> list[Subscription]:
        async with self._db.execute(f"SELECT {COLUMNS} FROM subscriptions") as cursor:
            return [Subscription(*row) async for row in cursor]
