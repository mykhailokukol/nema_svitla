from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import EditMessageText
from aiogram.types import BotCommandScopeChat, CallbackQuery, Message

from bot.dtek.models import SLOTS_PER_DAY, Slot, kyiv_now
from bot.handlers.menu import (
    GROUP_PATTERN,
    any_private_message,
    cmd_start,
    open_add,
    open_group,
    plain_group,
    remove_group,
    set_language,
    show,
    toggle_notification,
)
from bot.i18n import TRANSLATORS, Locale
from bot.middlewares.menu_owner import MenuOwnerMiddleware
from bot.screens import (
    GroupCallback,
    LanguageCallback,
    RemoveCallback,
    ToggleCallback,
    add_screen,
    group_screen,
    main_screen,
    menu_keyboard,
)
from bot.services.outages import ALL_NOTIFICATIONS, Notification
from bot.storage.language import SqliteLanguageStorage
from bot.storage.schedules import SqliteScheduleStorage
from bot.storage.subscriptions import SqliteSubscriptionStorage, Subscription

EN = TRANSLATORS[Locale.EN]
USER = SimpleNamespace(id=7, full_name="Ada <L>", username="ada", language_code="en")


def make_message(chat_id: int = 7, chat_type: str = "private", text: str | None = None):
    message = AsyncMock(spec=Message)
    # aiogram's methods return awaitables rather than being coroutine functions.
    message.answer, message.reply, message.edit_text = AsyncMock(), AsyncMock(), AsyncMock()
    message.chat = SimpleNamespace(id=chat_id, type=chat_type)
    message.text = text
    message.reply_to_message = None
    return message


def make_query(chat_id: int = 7, chat_type: str = "private", user: object = USER) -> AsyncMock:
    query = AsyncMock(spec=CallbackQuery)
    query.answer = AsyncMock()
    query.from_user = user
    query.message = make_message(chat_id, chat_type)
    return query


def shown(query: AsyncMock) -> tuple[str, object]:
    call = query.message.edit_text.await_args
    return call.args[0], call.kwargs["reply_markup"]


def toast(query: AsyncMock) -> str | None:
    return query.answer.await_args.args[0]


def labels(markup: object) -> list[list[str]]:
    return [[button.text for button in row] for row in markup.inline_keyboard]  # type: ignore[attr-defined]


# --- Screens ----------------------------------------------------------------------------------


def test_main_screen_lists_groups_with_their_notification_state() -> None:
    subscriptions = [
        Subscription(7, 7, "1.1", "Ada"),
        Subscription(7, 7, "2.2", "Ada", notifications=frozenset()),
        Subscription(7, 7, "3.1", "Ada", notifications=frozenset({Notification.NOW})),
    ]
    text, markup = main_screen(EN, subscriptions)
    assert text == EN("menu")
    assert labels(markup) == [
        ["🔔 Group 1.1", "🔕 Group 2.2"],
        ["🔔 Group 3.1"],
        [EN("btn_add_group")],
        [EN("btn_language")],
    ]


def test_empty_main_screen() -> None:
    text, markup = main_screen(EN, [])
    assert text == EN("menu_empty")
    assert labels(markup) == [[EN("btn_add_group")], [EN("btn_language")]]


def test_add_screen_marks_followed_groups() -> None:
    _, markup = add_screen(EN, {"1.2", "6.2"})
    assert labels(markup) == [
        ["1.1", "✅ 1.2", "2.1", "2.2"],
        ["3.1", "3.2", "4.1", "4.2"],
        ["5.1", "5.2", "6.1", "✅ 6.2"],
        [EN("btn_back")],
    ]


async def test_group_screen_shows_schedule_and_toggles(
    schedule_storage: SqliteScheduleStorage,
) -> None:
    await schedule_storage.save_all({"2.2": {kyiv_now().date(): (Slot.ON,) * SLOTS_PER_DAY}})
    subscription = Subscription(7, 7, "2.2", "Ada", notifications=frozenset({Notification.SOON}))
    text, markup = await group_screen(EN, subscription, schedule_storage)
    assert text.startswith(EN("group_header", group="2.2"))
    assert EN("no_outages") in text and text.endswith(EN("card_hint"))
    assert labels(markup) == [
        [f"🔕 {EN('notify_now')}"],
        [f"🔔 {EN('notify_soon')}"],
        [f"🔕 {EN('notify_changes')}"],
        [EN("btn_remove")],
        [EN("btn_back")],
    ]


# --- Messages ---------------------------------------------------------------------------------


async def test_start_in_private_chat_greets_and_opens_menu(
    subscription_storage: SqliteSubscriptionStorage,
) -> None:
    message = make_message()
    await cmd_start(message, USER, EN, subscription_storage)
    greeting, menu = message.answer.await_args_list
    assert greeting.args[0].startswith("Hi, <b>Ada &lt;L&gt;</b>!")
    assert greeting.kwargs["reply_markup"] == menu_keyboard(EN)
    text, markup = main_screen(EN, [])
    assert menu.args == (text,) and menu.kwargs == {"reply_markup": markup}


async def test_start_in_group_chat_replies_with_menu(
    subscription_storage: SqliteSubscriptionStorage,
) -> None:
    await subscription_storage.save(Subscription(-100, 7, "4.1", "Ada"))
    message = make_message(chat_id=-100, chat_type="supergroup")
    await cmd_start(message, USER, EN, subscription_storage)
    message.answer.assert_not_awaited()
    text, markup = main_screen(EN, [Subscription(-100, 7, "4.1", "Ada")])
    message.reply.assert_awaited_once_with(text, reply_markup=markup)


async def test_plain_group_text_follows_group(
    subscription_storage: SqliteSubscriptionStorage, schedule_storage: SqliteScheduleStorage
) -> None:
    await subscription_storage.save(Subscription(7, 7, "1.1", "Ada"))
    message = make_message(text=" 4,2 ")
    await plain_group(message, USER, EN, subscription_storage, schedule_storage)
    assert [s.group for s in await subscription_storage.for_user(7, 7)] == ["1.1", "4.2"]
    assert message.answer.await_args.args[0].startswith(EN("group_header", group="4.2"))


@pytest.mark.parametrize(
    ("text", "matches"), [("3.1", True), ("6,2", True), ("7.1", False), ("3.1 pls", False)]
)
def test_group_pattern(text: str, matches: bool) -> None:
    import re

    assert bool(re.match(GROUP_PATTERN, text)) is matches


async def test_any_private_text_opens_menu(subscription_storage: SqliteSubscriptionStorage) -> None:
    message = make_message(text=EN("btn_menu"))
    await any_private_message(message, USER, EN, subscription_storage)
    text, markup = main_screen(EN, [])
    message.answer.assert_awaited_once_with(text, reply_markup=markup)


# --- Buttons ----------------------------------------------------------------------------------


async def test_open_add_marks_followed_groups(
    subscription_storage: SqliteSubscriptionStorage,
) -> None:
    await subscription_storage.save(Subscription(7, 7, "3.2", "Ada"))
    query = make_query()
    await open_add(query, EN, subscription_storage)
    assert shown(query) == add_screen(EN, {"3.2"})


async def test_open_group_follows_it_once(
    subscription_storage: SqliteSubscriptionStorage, schedule_storage: SqliteScheduleStorage
) -> None:
    for expected_toast in (EN("group_added", group="5.1"), None):
        query = make_query(chat_id=-100, chat_type="group")
        await open_group(
            query, GroupCallback(group="5.1"), EN, subscription_storage, schedule_storage
        )
        assert toast(query) == expected_toast
    assert await subscription_storage.all() == [
        Subscription(-100, 7, "5.1", "Ada <L>", "ada", "en", ALL_NOTIFICATIONS)
    ]
    assert shown(query)[0].startswith(EN("group_header", group="5.1"))


async def test_toggle_notification(
    subscription_storage: SqliteSubscriptionStorage, schedule_storage: SqliteScheduleStorage
) -> None:
    await subscription_storage.save(Subscription(7, 7, "3.1", "Ada"))
    data = ToggleCallback(group="3.1", notification=Notification.SOON)

    query = make_query()
    await toggle_notification(query, data, EN, subscription_storage, schedule_storage)
    subscription = await subscription_storage.get(7, 7, "3.1")
    assert subscription is not None
    assert subscription.notifications == {Notification.NOW, Notification.CHANGES}
    assert shown(query) == await group_screen(EN, subscription, schedule_storage)

    await toggle_notification(make_query(), data, EN, subscription_storage, schedule_storage)
    subscription = await subscription_storage.get(7, 7, "3.1")
    assert subscription is not None and subscription.notifications == ALL_NOTIFICATIONS


async def test_toggle_for_group_no_longer_followed(
    subscription_storage: SqliteSubscriptionStorage, schedule_storage: SqliteScheduleStorage
) -> None:
    query = make_query()
    data = ToggleCallback(group="3.1", notification=Notification.NOW)
    await toggle_notification(query, data, EN, subscription_storage, schedule_storage)
    assert toast(query) == EN("not_tracked", group="3.1")
    assert shown(query) == main_screen(EN, [])
    assert await subscription_storage.all() == []


async def test_remove_group(subscription_storage: SqliteSubscriptionStorage) -> None:
    await subscription_storage.save(Subscription(7, 7, "3.1", "Ada"))
    await subscription_storage.save(Subscription(7, 7, "1.1", "Ada"))
    query = make_query()
    await remove_group(query, RemoveCallback(group="3.1"), EN, subscription_storage)
    assert toast(query) == EN("group_removed", group="3.1")
    assert shown(query) == main_screen(EN, [Subscription(7, 7, "1.1", "Ada")])


async def test_set_language_in_private_chat(
    language_storage: SqliteLanguageStorage, subscription_storage: SqliteSubscriptionStorage
) -> None:
    query, bot = make_query(), AsyncMock()
    await set_language(
        query, LanguageCallback(locale=Locale.RU), bot, language_storage, subscription_storage
    )
    ru = TRANSLATORS[Locale.RU]
    assert await language_storage.get(7) == Locale.RU
    assert shown(query) == main_screen(ru, [])
    assert bot.set_my_commands.await_args.kwargs["scope"] == BotCommandScopeChat(chat_id=7)
    bot.send_message.assert_awaited_once_with(
        7, ru("language_changed"), reply_markup=menu_keyboard(ru)
    )


async def test_set_language_in_group_chat_uses_a_toast(
    language_storage: SqliteLanguageStorage, subscription_storage: SqliteSubscriptionStorage
) -> None:
    query, bot = make_query(chat_id=-100, chat_type="group"), AsyncMock()
    await set_language(
        query, LanguageCallback(locale=Locale.EN), bot, language_storage, subscription_storage
    )
    bot.send_message.assert_not_awaited()
    assert toast(query) == EN("language_changed")


async def test_show_ignores_unchanged_message() -> None:
    query = make_query()
    query.message.edit_text.side_effect = TelegramBadRequest(
        EditMessageText(text=""), "Bad Request: message is not modified"
    )
    await show(query, main_screen(EN, []))
    query.answer.assert_awaited_once_with(None)


# --- Menu owner -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("chat_type", "owner_id", "presser_id", "allowed"),
    [
        ("private", 7, 8, True),
        ("supergroup", 7, 7, True),
        ("supergroup", 7, 8, False),
        ("supergroup", None, 8, True),  # the /start message is gone: nothing to check against
    ],
)
async def test_menu_owner(
    chat_type: str, owner_id: int | None, presser_id: int, allowed: bool
) -> None:
    query = make_query(chat_id=-100, chat_type=chat_type, user=SimpleNamespace(id=presser_id))
    if owner_id is not None:
        query.message.reply_to_message = SimpleNamespace(from_user=SimpleNamespace(id=owner_id))
    handler = AsyncMock()

    await MenuOwnerMiddleware()(handler, query, {"t": EN})

    assert handler.await_count == int(allowed)
    if not allowed:
        query.answer.assert_awaited_once_with(EN("not_your_menu"), show_alert=True)
