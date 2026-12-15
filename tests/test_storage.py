from dataclasses import replace
from datetime import date
from pathlib import Path

import aiosqlite

from bot.dtek.models import Slot
from bot.i18n import Locale
from bot.services.outages import ALL_NOTIFICATIONS, Notification
from bot.storage.database import open_database
from bot.storage.language import SqliteLanguageStorage, user_locale
from bot.storage.schedules import SqliteScheduleStorage
from bot.storage.settings import ScheduleStyle, SqliteSettingsStorage, UserSettings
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


async def test_settings_have_defaults_and_can_be_changed(
    db: aiosqlite.Connection, settings_storage: SqliteSettingsStorage
) -> None:
    assert await settings_storage.get(1) == UserSettings(ScheduleStyle.TEXT, announcements=True)
    await settings_storage.set(1, UserSettings(ScheduleStyle.CLOCK, announcements=False))
    assert await settings_storage.get(1) == UserSettings(ScheduleStyle.CLOCK, announcements=False)
    await settings_storage.set(1, UserSettings(ScheduleStyle.TEXT))
    assert await settings_storage.get(1) == UserSettings(ScheduleStyle.TEXT)
    await db.execute("UPDATE user_settings SET style = 'gone', announcements = 0")
    assert await settings_storage.get(1) == UserSettings(ScheduleStyle.TEXT, announcements=False)


async def test_announcement_is_empty_until_saved(
    schedule_storage: SqliteScheduleStorage,
) -> None:
    assert await schedule_storage.load_announcement() == ""
    await schedule_storage.save_announcement("first")
    await schedule_storage.save_announcement("second")
    assert await schedule_storage.load_announcement() == "second"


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
    second = Subscription(1, 1, "1.1", "Ada", notifications=frozenset({Notification.SOON}))
    muted = Subscription(1, 1, "2.2", "Ada", notifications=frozenset())
    in_group = Subscription(chat_id=-100, user_id=1, group="1.2", full_name="Ada", username="ada")
    other = Subscription(chat_id=-100, user_id=2, group="1.2", full_name="Bob")
    for subscription in (private, second, muted, in_group, other):
        await subscription_storage.save(subscription)

    assert private.is_private and not in_group.is_private
    assert private.notifications == ALL_NOTIFICATIONS
    assert await subscription_storage.get(-100, 1, "1.2") == in_group
    assert await subscription_storage.get(-100, 1, "3.1") is None
    assert await subscription_storage.for_user(1, 1) == [second, muted, private]  # by group

    updated = replace(private, notifications=frozenset({Notification.NOW}))
    await subscription_storage.save(updated)
    assert await subscription_storage.get(1, 1, "3.1") == updated

    assert await subscription_storage.delete(1, 1, "3.1") is True
    assert await subscription_storage.delete(1, 1, "3.1") is False
    assert await subscription_storage.for_user(1, 1) == [second, muted]
    await subscription_storage.delete_chat(-100)
    assert await subscription_storage.all() == [second, muted]


async def test_single_group_subscriptions_are_migrated(tmp_path: Path) -> None:
    path = tmp_path / "bot.sqlite3"
    async with aiosqlite.connect(path) as db:  # the first version's table
        await db.executescript(
            """
            CREATE TABLE subscriptions (
                chat_id INTEGER NOT NULL, user_id INTEGER NOT NULL, outage_group TEXT NOT NULL,
                full_name TEXT NOT NULL, username TEXT, language_code TEXT,
                PRIMARY KEY (chat_id, user_id)
            );
            INSERT INTO subscriptions VALUES (1, 1, '3.1', 'Ada', 'ada', 'en');
            INSERT INTO subscriptions VALUES (-100, 2, '1.2', 'Bob', NULL, NULL);
            """
        )
    for _ in range(2):  # the migration runs once; reopening is harmless
        async with open_database(path) as db:
            assert await SqliteSubscriptionStorage(db).all() == [
                Subscription(-100, 2, "1.2", "Bob"),
                Subscription(1, 1, "3.1", "Ada", "ada", "en"),
            ]


async def test_schedules_roundtrip_and_replace(schedule_storage: SqliteScheduleStorage) -> None:
    day = date(2026, 11, 30)
    slots = (Slot.ON, Slot.OFF, Slot.MAYBE) * 16
    await schedule_storage.save_all({"1.1": {day: slots}, "2.2": {}})
    assert await schedule_storage.load_all() == {"1.1": {day: slots}}

    await schedule_storage.save_all({"1.2": {day: slots}})
    assert await schedule_storage.load_all() == {"1.2": {day: slots}}
