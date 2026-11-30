from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command, CommandObject
from aiogram.types import Message, User

from bot.dtek.models import kyiv_now, normalize_group
from bot.formatting import format_schedule
from bot.i18n import Translator
from bot.services.outages import ScheduleStorage
from bot.storage.subscriptions import Subscription, SubscriptionStorage

router = Router(name=__name__)

# In private chats a bare "3.1" is enough. In group chats the bot only sees commands
# (Telegram privacy mode), so /group 3.1 is used there.
GROUP_PATTERN = r"^\s*[1-6][.,][12]\s*$"


async def schedule_text(t: Translator, group: str, schedule_storage: ScheduleStorage) -> str:
    today = kyiv_now().date()
    days = (await schedule_storage.load_all()).get(group, {})
    upcoming = {day: slots for day, slots in days.items() if day >= today}
    return format_schedule(t, group, upcoming) if upcoming else t("schedule_unknown")


async def subscribe(
    message: Message,
    user: User,
    group: str,
    t: Translator,
    subscription_storage: SubscriptionStorage,
    schedule_storage: ScheduleStorage,
) -> None:
    await subscription_storage.save(
        Subscription(
            chat_id=message.chat.id,
            user_id=user.id,
            group=group,
            full_name=user.full_name,
            username=user.username,
            language_code=user.language_code,
        )
    )
    schedule = await schedule_text(t, group, schedule_storage)
    await message.answer(f"{t('group_saved', group=group)}\n\n{schedule}")


@router.message(Command("group"), F.from_user.as_("user"))
async def cmd_group(
    message: Message,
    command: CommandObject,
    user: User,
    t: Translator,
    subscription_storage: SubscriptionStorage,
    schedule_storage: ScheduleStorage,
) -> None:
    group = normalize_group(command.args)
    if group is not None:
        await subscribe(message, user, group, t, subscription_storage, schedule_storage)
        return
    current = await subscription_storage.get(message.chat.id, user.id)
    if current is not None and command.args is None:
        await message.answer(t("group_current", group=current.group))
    else:
        await message.answer(t("group_usage"))


@router.message(
    F.chat.type == ChatType.PRIVATE, F.text.regexp(GROUP_PATTERN), F.from_user.as_("user")
)
async def plain_group(
    message: Message,
    user: User,
    t: Translator,
    subscription_storage: SubscriptionStorage,
    schedule_storage: ScheduleStorage,
) -> None:
    group = normalize_group(message.text)
    assert group is not None  # guaranteed by GROUP_PATTERN
    await subscribe(message, user, group, t, subscription_storage, schedule_storage)


@router.message(Command("schedule"), F.from_user.as_("user"))
async def cmd_schedule(
    message: Message,
    user: User,
    t: Translator,
    subscription_storage: SubscriptionStorage,
    schedule_storage: ScheduleStorage,
) -> None:
    subscription = await subscription_storage.get(message.chat.id, user.id)
    if subscription is None:
        await message.answer(t("not_subscribed"))
        return
    await message.answer(await schedule_text(t, subscription.group, schedule_storage))


@router.message(Command("stop"), F.from_user.as_("user"))
async def cmd_stop(
    message: Message, user: User, t: Translator, subscription_storage: SubscriptionStorage
) -> None:
    deleted = await subscription_storage.delete(message.chat.id, user.id)
    await message.answer(t("unsubscribed" if deleted else "not_subscribed"))
