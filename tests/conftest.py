from collections.abc import AsyncIterator
from pathlib import Path

import aiosqlite
import pytest

from bot.storage.database import open_database
from bot.storage.language import SqliteLanguageStorage
from bot.storage.schedules import SqliteScheduleStorage
from bot.storage.settings import SqliteSettingsStorage
from bot.storage.subscriptions import SqliteSubscriptionStorage


@pytest.fixture
async def db(tmp_path: Path) -> AsyncIterator[aiosqlite.Connection]:
    async with open_database(tmp_path / "bot.sqlite3") as db:
        yield db


@pytest.fixture
def language_storage(db: aiosqlite.Connection) -> SqliteLanguageStorage:
    return SqliteLanguageStorage(db)


@pytest.fixture
def subscription_storage(db: aiosqlite.Connection) -> SqliteSubscriptionStorage:
    return SqliteSubscriptionStorage(db)


@pytest.fixture
def settings_storage(db: aiosqlite.Connection) -> SqliteSettingsStorage:
    return SqliteSettingsStorage(db)


@pytest.fixture
def schedule_storage(db: aiosqlite.Connection) -> SqliteScheduleStorage:
    return SqliteScheduleStorage(db)
