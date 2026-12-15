from datetime import date
from unittest.mock import AsyncMock

from aiogram.exceptions import TelegramForbiddenError
from aiogram.methods import SendMessage

from bot.dtek.models import SLOTS_PER_DAY, Slot
from bot.formatting import format_update
from bot.i18n import TRANSLATORS, Locale
from bot.notifier import OutageNotifier
from bot.services.outages import Event, GroupUpdate, Notification
from bot.storage.language import SqliteLanguageStorage
from bot.storage.schedules import SqliteScheduleStorage
from bot.storage.settings import ScheduleStyle, SqliteSettingsStorage, UserSettings
from bot.storage.subscriptions import SqliteSubscriptionStorage, Subscription

UPDATE = GroupUpdate(events=(Event.OFF_NOW,))
UPDATE_DAY = date(2026, 12, 4)


def sent(bot: AsyncMock) -> dict[int, list[str]]:
    result: dict[int, list[str]] = {}
    for call in bot.send_message.await_args_list:
        result.setdefault(call.args[0], []).append(call.args[1])
    return result


async def test_private_chat_gets_message_in_user_language_without_mention(
    subscription_storage: SqliteSubscriptionStorage,
    language_storage: SqliteLanguageStorage,
    settings_storage: SqliteSettingsStorage,
    schedule_storage: SqliteScheduleStorage,
) -> None:
    await subscription_storage.save(Subscription(1, 1, "3.1", "Ada", "ada", language_code="en"))
    await subscription_storage.save(Subscription(2, 2, "4.1", "Bob"))  # group without update
    bot = AsyncMock()

    await OutageNotifier(
        bot, subscription_storage, language_storage, settings_storage, schedule_storage
    ).notify({"3.1": UPDATE})

    assert sent(bot) == {1: [format_update(TRANSLATORS[Locale.EN], "3.1", UPDATE)]}


async def test_group_chat_mentions_users_per_group_and_language(
    subscription_storage: SqliteSubscriptionStorage,
    language_storage: SqliteLanguageStorage,
    settings_storage: SqliteSettingsStorage,
    schedule_storage: SqliteScheduleStorage,
) -> None:
    chat = -100
    for subscription in (
        Subscription(chat, 1, "3.1", "Ada", "ada"),
        Subscription(chat, 2, "3.1", "Bob"),
        Subscription(chat, 3, "3.1", "Eve", "eve", language_code="en"),
        Subscription(chat, 4, "1.2", "Max", "max"),
    ):
        await subscription_storage.save(subscription)
    bot = AsyncMock()

    await OutageNotifier(
        bot, subscription_storage, language_storage, settings_storage, schedule_storage
    ).notify({"3.1": UPDATE, "1.2": UPDATE})

    uk, en = TRANSLATORS[Locale.UK], TRANSLATORS[Locale.EN]
    assert sorted(sent(bot)[chat]) == sorted(
        [
            '@ada <a href="tg://user?id=2">Bob</a>\n' + format_update(uk, "3.1", UPDATE),
            "@eve\n" + format_update(en, "3.1", UPDATE),
            "@max\n" + format_update(uk, "1.2", UPDATE),
        ]
    )


async def test_blocked_chat_is_unsubscribed(
    subscription_storage: SqliteSubscriptionStorage,
    language_storage: SqliteLanguageStorage,
    settings_storage: SqliteSettingsStorage,
    schedule_storage: SqliteScheduleStorage,
) -> None:
    await subscription_storage.save(Subscription(1, 1, "3.1", "Ada"))
    await subscription_storage.save(Subscription(2, 2, "3.1", "Bob"))
    bot = AsyncMock()
    bot.send_message.side_effect = [
        TelegramForbiddenError(SendMessage(chat_id=1, text=""), "bot was blocked by the user"),
        None,
    ]

    await OutageNotifier(
        bot, subscription_storage, language_storage, settings_storage, schedule_storage
    ).notify({"3.1": UPDATE})

    assert [s.chat_id for s in await subscription_storage.all()] == [2]


async def test_each_subscription_gets_only_the_notifications_it_wants(
    subscription_storage: SqliteSubscriptionStorage,
    language_storage: SqliteLanguageStorage,
    settings_storage: SqliteSettingsStorage,
    schedule_storage: SqliteScheduleStorage,
) -> None:
    def follow(chat: int, user: int, group: str, *enabled: Notification) -> Subscription:
        return Subscription(chat, user, group, "U", f"u{user}", notifications=frozenset(enabled))

    chat = -100
    for subscription in (
        follow(1, 1, "3.1", Notification.NOW),
        follow(1, 1, "1.1", *Notification),  # a second group of the same user
        follow(2, 2, "3.1"),  # muted
        follow(chat, 3, "3.1", Notification.SOON, Notification.CHANGES),
        follow(chat, 4, "3.1", Notification.CHANGES),
    ):
        await subscription_storage.save(subscription)
    changed = {UPDATE_DAY: (Slot.ON,) * SLOTS_PER_DAY}
    update = GroupUpdate(events=(Event.ON_NOW, Event.OFF_SOON), changed=changed)
    bot = AsyncMock()

    await OutageNotifier(
        bot, subscription_storage, language_storage, settings_storage, schedule_storage
    ).notify({"3.1": update, "1.1": update})

    uk = TRANSLATORS[Locale.UK]
    assert sent(bot) == {
        1: [
            format_update(uk, "1.1", update),
            format_update(uk, "3.1", GroupUpdate(events=(Event.ON_NOW,))),
        ],
        chat: [
            "@u3\n" + format_update(uk, "3.1", GroupUpdate((Event.OFF_SOON,), changed)),
            "@u4\n" + format_update(uk, "3.1", GroupUpdate(changed=changed)),
        ],
    }


async def test_clock_style_sends_schedule_changes_as_a_dial(
    subscription_storage: SqliteSubscriptionStorage,
    language_storage: SqliteLanguageStorage,
    settings_storage: SqliteSettingsStorage,
    schedule_storage: SqliteScheduleStorage,
) -> None:
    await subscription_storage.save(Subscription(1, 1, "3.1", "Ada"))  # text style
    await subscription_storage.save(Subscription(2, 2, "3.1", "Bob"))
    await settings_storage.set(2, UserSettings(ScheduleStyle.CLOCK))
    changed = {UPDATE_DAY: (Slot.ON,) * SLOTS_PER_DAY}
    bot = AsyncMock()

    notifier = OutageNotifier(
        bot, subscription_storage, language_storage, settings_storage, schedule_storage
    )
    await notifier.notify({"3.1": GroupUpdate(changed=changed)})
    await notifier.notify({"3.1": UPDATE})  # only events: no schedule, so plain text

    uk = TRANSLATORS[Locale.UK]
    assert sent(bot) == {
        1: [
            format_update(uk, "3.1", GroupUpdate(changed=changed)),
            format_update(uk, "3.1", UPDATE),
        ],
        2: [format_update(uk, "3.1", UPDATE)],
    }
    (call,) = bot.send_photo.await_args_list
    assert call.args[0] == 2
    assert call.args[1].data.startswith(b"\x89PNG")
    assert call.kwargs["caption"] == format_update(
        uk, "3.1", GroupUpdate(changed=changed), ScheduleStyle.CLOCK
    )
    assert uk("dial_legend") in call.kwargs["caption"]


async def test_announcement_is_added_unless_the_user_turned_it_off(
    subscription_storage: SqliteSubscriptionStorage,
    language_storage: SqliteLanguageStorage,
    settings_storage: SqliteSettingsStorage,
    schedule_storage: SqliteScheduleStorage,
) -> None:
    chat = -100
    for user in (1, 2, 3):
        await subscription_storage.save(Subscription(chat, user, "3.1", "U", f"u{user}"))
    await settings_storage.set(3, UserSettings(announcements=False))
    await schedule_storage.save_announcement("Аварійні роботи <на Пересипі>")
    bot = AsyncMock()

    await OutageNotifier(
        bot, subscription_storage, language_storage, settings_storage, schedule_storage
    ).notify({"3.1": UPDATE})

    uk = TRANSLATORS[Locale.UK]
    announcement = uk("announcement", text="Аварійні роботи <на Пересипі>")
    assert "&lt;на Пересипі&gt;" in announcement
    assert sorted(sent(bot)[chat]) == [
        "@u1 @u2\n" + format_update(uk, "3.1", UPDATE) + "\n\n" + announcement,
        "@u3\n" + format_update(uk, "3.1", UPDATE),
    ]
