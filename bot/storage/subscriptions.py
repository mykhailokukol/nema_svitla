from dataclasses import dataclass
from typing import Protocol

import aiosqlite

from bot.services.outages import ALL_NOTIFICATIONS, Notification


@dataclass(frozen=True)
class Subscription:
    """A user following one outage group in a chat (their private chat or a group chat).

    A user can follow several groups in the same chat, each with its own notification settings.
    """

    chat_id: int
    user_id: int
    group: str
    full_name: str
    username: str | None = None
    language_code: str | None = None
    notifications: frozenset[Notification] = ALL_NOTIFICATIONS

    @property
    def is_private(self) -> bool:
        return self.chat_id == self.user_id  # Telegram private chat id == user id


class SubscriptionStorage(Protocol):
    async def save(self, subscription: Subscription) -> None: ...

    async def get(self, chat_id: int, user_id: int, group: str) -> Subscription | None: ...

    async def for_user(self, chat_id: int, user_id: int) -> list[Subscription]: ...

    async def delete(self, chat_id: int, user_id: int, group: str) -> bool: ...

    async def delete_chat(self, chat_id: int) -> None: ...

    async def all(self) -> list[Subscription]: ...


COLUMNS = "chat_id, user_id, outage_group, full_name, username, language_code, notifications"


def _to_row(s: Subscription) -> tuple[object, ...]:
    notifications = ",".join(sorted(s.notifications))
    return (s.chat_id, s.user_id, s.group, s.full_name, s.username, s.language_code, notifications)


def _from_row(row: aiosqlite.Row | tuple[object, ...]) -> Subscription:
    *fields, notifications = row
    enabled = frozenset(Notification(value) for value in str(notifications).split(",") if value)
    return Subscription(*fields, notifications=enabled)


class SqliteSubscriptionStorage:
    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    async def save(self, subscription: Subscription) -> None:
        await self._db.execute(
            f"INSERT OR REPLACE INTO group_subscriptions ({COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?)",
            _to_row(subscription),
        )
        await self._db.commit()

    async def get(self, chat_id: int, user_id: int, group: str) -> Subscription | None:
        async with self._db.execute(
            f"SELECT {COLUMNS} FROM group_subscriptions"
            " WHERE chat_id = ? AND user_id = ? AND outage_group = ?",
            (chat_id, user_id, group),
        ) as cursor:
            row = await cursor.fetchone()
        return _from_row(row) if row else None

    async def for_user(self, chat_id: int, user_id: int) -> list[Subscription]:
        async with self._db.execute(
            f"SELECT {COLUMNS} FROM group_subscriptions"
            " WHERE chat_id = ? AND user_id = ? ORDER BY outage_group",
            (chat_id, user_id),
        ) as cursor:
            return [_from_row(row) async for row in cursor]

    async def delete(self, chat_id: int, user_id: int, group: str) -> bool:
        cursor = await self._db.execute(
            "DELETE FROM group_subscriptions"
            " WHERE chat_id = ? AND user_id = ? AND outage_group = ?",
            (chat_id, user_id, group),
        )
        await self._db.commit()
        return cursor.rowcount > 0

    async def delete_chat(self, chat_id: int) -> None:
        await self._db.execute("DELETE FROM group_subscriptions WHERE chat_id = ?", (chat_id,))
        await self._db.commit()

    async def all(self) -> list[Subscription]:
        async with self._db.execute(
            f"SELECT {COLUMNS} FROM group_subscriptions ORDER BY chat_id, user_id, outage_group"
        ) as cursor:
            return [_from_row(row) async for row in cursor]
