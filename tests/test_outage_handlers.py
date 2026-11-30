from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram.filters import CommandObject

from bot.dtek.models import SLOTS_PER_DAY, Slot, kyiv_now
from bot.handlers.outages import GROUP_PATTERN, cmd_group, cmd_schedule, cmd_stop, plain_group
from bot.i18n import TRANSLATORS, Locale
from bot.storage.schedules import SqliteScheduleStorage
from bot.storage.subscriptions import SqliteSubscriptionStorage, Subscription

EN = TRANSLATORS[Locale.EN]
USER = SimpleNamespace(id=7, full_name="Ada", username="ada", language_code="en")


def make_message(chat_id: int = 7, text: str | None = None) -> AsyncMock:
    return AsyncMock(chat=SimpleNamespace(id=chat_id), text=text)


def group_command(args: str | None) -> CommandObject:
    return CommandObject(prefix="/", command="group", args=args)


def answer(message: AsyncMock) -> str:
    return message.answer.await_args.args[0]


async def test_group_subscribes_and_shows_schedule(
    subscription_storage: SqliteSubscriptionStorage, schedule_storage: SqliteScheduleStorage
) -> None:
    today = kyiv_now().date()
    await schedule_storage.save_all(
        {"3.1": {today - timedelta(days=1): (Slot.OFF,) * 48, today: (Slot.ON,) * SLOTS_PER_DAY}}
    )
    message = make_message(chat_id=-100)

    await cmd_group(
        message, group_command("3,1"), USER, EN, subscription_storage, schedule_storage
    )

    assert await subscription_storage.get(-100, 7) == Subscription(
        chat_id=-100, user_id=7, group="3.1", full_name="Ada", username="ada", language_code="en"
    )
    text = answer(message)
    assert text.startswith(EN("group_saved", group="3.1"))
    assert EN("no_outages") in text
    assert today.strftime("%d.%m") in text
    assert (today - timedelta(days=1)).strftime("%d.%m") not in text  # past days hidden


async def test_group_without_schedule_yet(
    subscription_storage: SqliteSubscriptionStorage, schedule_storage: SqliteScheduleStorage
) -> None:
    message = make_message()
    await cmd_group(message, group_command("1.1"), USER, EN, subscription_storage, schedule_storage)
    assert answer(message).endswith(EN("schedule_unknown"))


@pytest.mark.parametrize("args", ["9.9", "abc", None])
async def test_group_usage_when_not_subscribed(
    args: str | None,
    subscription_storage: SqliteSubscriptionStorage,
    schedule_storage: SqliteScheduleStorage,
) -> None:
    message = make_message()
    await cmd_group(message, group_command(args), USER, EN, subscription_storage, schedule_storage)
    message.answer.assert_awaited_once_with(EN("group_usage"))
    assert await subscription_storage.all() == []


async def test_group_without_args_shows_current(
    subscription_storage: SqliteSubscriptionStorage, schedule_storage: SqliteScheduleStorage
) -> None:
    await subscription_storage.save(Subscription(7, 7, "2.2", "Ada"))
    message = make_message()
    await cmd_group(message, group_command(None), USER, EN, subscription_storage, schedule_storage)
    message.answer.assert_awaited_once_with(EN("group_current", group="2.2"))


async def test_plain_group_text(
    subscription_storage: SqliteSubscriptionStorage, schedule_storage: SqliteScheduleStorage
) -> None:
    message = make_message(text=" 4.2 ")
    await plain_group(message, USER, EN, subscription_storage, schedule_storage)
    subscription = await subscription_storage.get(7, 7)
    assert subscription is not None and subscription.group == "4.2"


@pytest.mark.parametrize(
    ("text", "matches"), [("3.1", True), ("6,2", True), ("7.1", False), ("3.1 pls", False)]
)
def test_group_pattern(text: str, matches: bool) -> None:
    import re

    assert bool(re.match(GROUP_PATTERN, text)) is matches


async def test_schedule_requires_subscription(
    subscription_storage: SqliteSubscriptionStorage, schedule_storage: SqliteScheduleStorage
) -> None:
    message = make_message()
    await cmd_schedule(message, USER, EN, subscription_storage, schedule_storage)
    message.answer.assert_awaited_once_with(EN("not_subscribed"))


async def test_schedule_shows_group(
    subscription_storage: SqliteSubscriptionStorage, schedule_storage: SqliteScheduleStorage
) -> None:
    await subscription_storage.save(Subscription(7, 7, "2.2", "Ada"))
    await schedule_storage.save_all({"2.2": {kyiv_now().date(): (Slot.ON,) * SLOTS_PER_DAY}})
    message = make_message()
    await cmd_schedule(message, USER, EN, subscription_storage, schedule_storage)
    assert answer(message).startswith(EN("group_header", group="2.2"))


async def test_stop(subscription_storage: SqliteSubscriptionStorage) -> None:
    await subscription_storage.save(Subscription(7, 7, "2.2", "Ada"))
    message = make_message()
    await cmd_stop(message, USER, EN, subscription_storage)
    await cmd_stop(message, USER, EN, subscription_storage)
    assert [call.args[0] for call in message.answer.await_args_list] == [
        EN("unsubscribed"),
        EN("not_subscribed"),
    ]
