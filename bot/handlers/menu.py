"""The button UI. /start opens the main menu; every other action is an inline button."""

from dataclasses import replace

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, Message, User

from bot.commands import set_chat_commands
from bot.dtek.models import GROUPS, normalize_group
from bot.i18n import TRANSLATORS, Translator
from bot.middlewares.menu_owner import MenuOwnerMiddleware
from bot.screens import (
    GroupCallback,
    LanguageCallback,
    NavCallback,
    Page,
    RemoveCallback,
    Screen,
    ToggleCallback,
    add_screen,
    group_screen,
    language_screen,
    main_screen,
    menu_keyboard,
)
from bot.services.outages import ScheduleStorage
from bot.storage.language import LanguageStorage
from bot.storage.subscriptions import Subscription, SubscriptionStorage

router = Router(name=__name__)
router.callback_query.filter(F.message)  # buttons always sit on a message in a chat
router.callback_query.outer_middleware(MenuOwnerMiddleware())

# In private chats sending "3.1" is a shortcut for adding that group.
GROUP_PATTERN = r"^\s*[1-6][.,][12]\s*$"


async def follow(
    chat_id: int, user: User, group: str, subscription_storage: SubscriptionStorage
) -> tuple[Subscription, bool]:
    """The user's subscription to `group` in this chat, created if missing; and whether it's new."""
    existing = await subscription_storage.get(chat_id, user.id, group)
    if existing is not None:
        return existing, False
    subscription = Subscription(
        chat_id=chat_id,
        user_id=user.id,
        group=group,
        full_name=user.full_name,
        username=user.username,
        language_code=user.language_code,
    )
    await subscription_storage.save(subscription)
    return subscription, True


async def user_main_screen(
    t: Translator, chat_id: int, user_id: int, subscription_storage: SubscriptionStorage
) -> Screen:
    return main_screen(t, await subscription_storage.for_user(chat_id, user_id))


async def show(query: CallbackQuery, screen: Screen, toast: str | None = None) -> None:
    """Replace the pressed menu message with `screen`."""
    text, markup = screen
    message = query.message
    if isinstance(message, Message):
        try:
            await message.edit_text(text, reply_markup=markup)
        except TelegramBadRequest as error:
            if "message is not modified" not in error.message:
                raise
    elif message is not None and query.bot is not None:
        # Telegram no longer shares the old message's content; send the screen anew.
        await query.bot.send_message(message.chat.id, text, reply_markup=markup)
    await query.answer(toast)


# --- Messages -------------------------------------------------------------------------------


@router.message(CommandStart(), F.from_user.as_("user"))
async def cmd_start(
    message: Message, user: User, t: Translator, subscription_storage: SubscriptionStorage
) -> None:
    text, markup = await user_main_screen(t, message.chat.id, user.id, subscription_storage)
    if message.chat.type == ChatType.PRIVATE:
        await message.answer(t("start", name=user.full_name), reply_markup=menu_keyboard(t))
        await message.answer(text, reply_markup=markup)
    else:
        # The reply marks whose menu this is: only that user can press its buttons.
        await message.reply(text, reply_markup=markup)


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
    subscription, _ = await follow(message.chat.id, user, group, subscription_storage)
    text, markup = await group_screen(t, subscription, schedule_storage)
    await message.answer(text, reply_markup=markup)


@router.message(F.chat.type == ChatType.PRIVATE, F.from_user.as_("user"))
async def any_private_message(
    message: Message, user: User, t: Translator, subscription_storage: SubscriptionStorage
) -> None:
    """The "Menu" button, and anything else typed in a private chat, opens the main menu."""
    text, markup = await user_main_screen(t, message.chat.id, user.id, subscription_storage)
    await message.answer(text, reply_markup=markup)


# --- Buttons ----------------------------------------------------------------------------------


@router.callback_query(NavCallback.filter(F.page == Page.MAIN))
async def open_main(
    query: CallbackQuery, t: Translator, subscription_storage: SubscriptionStorage
) -> None:
    chat_id = query.message.chat.id
    await show(query, await user_main_screen(t, chat_id, query.from_user.id, subscription_storage))


@router.callback_query(NavCallback.filter(F.page == Page.ADD))
async def open_add(
    query: CallbackQuery, t: Translator, subscription_storage: SubscriptionStorage
) -> None:
    chat_id = query.message.chat.id
    tracked = {s.group for s in await subscription_storage.for_user(chat_id, query.from_user.id)}
    await show(query, add_screen(t, tracked))


@router.callback_query(GroupCallback.filter(F.group.in_(GROUPS)))
async def open_group(
    query: CallbackQuery,
    callback_data: GroupCallback,
    t: Translator,
    subscription_storage: SubscriptionStorage,
    schedule_storage: ScheduleStorage,
) -> None:
    chat_id = query.message.chat.id
    group = callback_data.group
    subscription, added = await follow(chat_id, query.from_user, group, subscription_storage)
    toast = t("group_added", group=group) if added else None
    await show(query, await group_screen(t, subscription, schedule_storage), toast)


@router.callback_query(ToggleCallback.filter())
async def toggle_notification(
    query: CallbackQuery,
    callback_data: ToggleCallback,
    t: Translator,
    subscription_storage: SubscriptionStorage,
    schedule_storage: ScheduleStorage,
) -> None:
    chat_id, user_id = query.message.chat.id, query.from_user.id
    subscription = await subscription_storage.get(chat_id, user_id, callback_data.group)
    if subscription is None:  # removed meanwhile, e.g. from another copy of the menu
        screen = await user_main_screen(t, chat_id, user_id, subscription_storage)
        await show(query, screen, t("not_tracked", group=callback_data.group))
        return
    subscription = replace(
        subscription, notifications=subscription.notifications ^ {callback_data.notification}
    )
    await subscription_storage.save(subscription)
    await show(query, await group_screen(t, subscription, schedule_storage))


@router.callback_query(RemoveCallback.filter())
async def remove_group(
    query: CallbackQuery,
    callback_data: RemoveCallback,
    t: Translator,
    subscription_storage: SubscriptionStorage,
) -> None:
    chat_id, user_id = query.message.chat.id, query.from_user.id
    await subscription_storage.delete(chat_id, user_id, callback_data.group)
    screen = await user_main_screen(t, chat_id, user_id, subscription_storage)
    await show(query, screen, t("group_removed", group=callback_data.group))


@router.callback_query(NavCallback.filter(F.page == Page.LANGUAGE))
async def open_language(query: CallbackQuery, t: Translator) -> None:
    await show(query, language_screen(t))


@router.callback_query(LanguageCallback.filter())
async def set_language(
    query: CallbackQuery,
    callback_data: LanguageCallback,
    bot: Bot,
    language_storage: LanguageStorage,
    subscription_storage: SubscriptionStorage,
) -> None:
    t = TRANSLATORS[callback_data.locale]  # reply in the newly chosen language
    chat = query.message.chat
    user_id = query.from_user.id
    await language_storage.set(user_id, callback_data.locale)
    await set_chat_commands(bot, user_id, t)
    screen = await user_main_screen(t, chat.id, user_id, subscription_storage)
    if chat.type == ChatType.PRIVATE:
        await show(query, screen)
        # A new message is the only way to relabel the "Menu" button under the input field.
        await bot.send_message(chat.id, t("language_changed"), reply_markup=menu_keyboard(t))
    else:
        await show(query, screen, t("language_changed"))
