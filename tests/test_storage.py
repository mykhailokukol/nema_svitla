from datetime import date
from pathlib import Path

import aiosqlite

from bot.dtek.models import Slot
from bot.i18n import Locale
from bot.storage.database import open_database
from bot.storage.language import SqliteLanguageStorage, user_locale
from bot.storage.schedules import SqliteScheduleStorage
from bot.storage.subscriptions import SqliteSubscriptionStorage, Subscription


async def test_unknown_user_has_no_language(language_storage: SqliteLanguageStorage) -> None:
    assert await language_storage.get(1) is None


async def test_set_then_overwrite_language(language_storage: SqliteLanguageStorage) -> None:
    await language_storage.set(1, Locale.EN)
    await language_storage.set(1, Locale.RU)
    assert await language_storage.get(1) == Locale.RU


async def test_unsupported_saved_language_is_ignored(
    db: aiosqlite.Connection, language_storage: SqliteLanguageStorage
) -> None:
    await db.execute("INSERT INTO users (user_id, language) VALUES (1, 'xx')")
    assert await language_storage.get(1) is None


async def test_user_locale_prefers_saved(language_storage: SqliteLanguageStorage) -> None:
    assert await user_locale(language_storage, 1, "en") == Locale.EN
    await language_storage.set(1, Locale.RU)
    assert await user_locale(language_storage, 1, "en") == Locale.RU


async def test_data_persists_across_connections(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "bot.sqlite3"
    async with open_database(path) as db:
        await SqliteLanguageStorage(db).set(1, Locale.EN)
    async with open_database(path) as db:
        assert await SqliteLanguageStorage(db).get(1) == Locale.EN


async def test_subscriptions(subscription_storage: SqliteSubscriptionStorage) -> None:
    private = Subscription(chat_id=1, user_id=1, group="3.1", full_name="Ada", language_code="en")
    in_group = Subscription(chat_id=-100, user_id=1, group="1.2", full_name="Ada", username="ada")
    other = Subscription(chat_id=-100, user_id=2, group="1.2", full_name="Bob")
    for subscription in (private, in_group, other):
        await subscription_storage.save(subscription)

    assert private.is_private and not in_group.is_private
    assert await subscription_storage.get(-100, 1) == in_group

    moved = Subscription(chat_id=1, user_id=1, group="6.2", full_name="Ada")
    await subscription_storage.save(moved)
    assert await subscription_storage.get(1, 1) == moved

    assert await subscription_storage.delete(1, 1) is True
    assert await subscription_storage.delete(1, 1) is False
    await subscription_storage.delete_chat(-100)
    assert await subscription_storage.all() == []


async def test_schedules_roundtrip_and_replace(schedule_storage: SqliteScheduleStorage) -> None:
    day = date(2026, 11, 30)
    slots = (Slot.ON, Slot.OFF, Slot.MAYBE) * 16
    await schedule_storage.save_all({"1.1": {day: slots}, "2.2": {}})
    assert await schedule_storage.load_all() == {"1.1": {day: slots}}

    await schedule_storage.save_all({"1.2": {day: slots}})
    assert await schedule_storage.load_all() == {"1.2": {day: slots}}
