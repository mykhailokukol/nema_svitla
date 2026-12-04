"""Every screen of the button UI: its text, its keyboard, and the callback data the buttons send."""

from enum import StrEnum

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.dtek.models import GROUPS, kyiv_now
from bot.formatting import format_schedule
from bot.i18n import LANGUAGE_NAMES, Locale, Translator
from bot.services.outages import Notification, ScheduleStorage
from bot.storage.subscriptions import Subscription

Screen = tuple[str, InlineKeyboardMarkup]


class Page(StrEnum):
    MAIN = "main"
    ADD = "add"
    LANGUAGE = "language"


class NavCallback(CallbackData, prefix="nav"):
    page: Page


class GroupCallback(CallbackData, prefix="grp"):
    """Open a group's card, starting to follow it if the user doesn't yet."""

    group: str


class ToggleCallback(CallbackData, prefix="tgl"):
    group: str
    notification: Notification


class RemoveCallback(CallbackData, prefix="rm"):
    group: str


class LanguageCallback(CallbackData, prefix="lang"):
    locale: Locale


def bell(on: bool) -> str:
    return "🔔" if on else "🔕"


def back_button(builder: InlineKeyboardBuilder, t: Translator) -> None:
    builder.button(text=t("btn_back"), callback_data=NavCallback(page=Page.MAIN))


def menu_keyboard(t: Translator) -> ReplyKeyboardMarkup:
    """The persistent button under the input field in private chats; any text opens the menu."""
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t("btn_menu"))]], resize_keyboard=True, is_persistent=True
    )


def main_screen(t: Translator, subscriptions: list[Subscription]) -> Screen:
    builder = InlineKeyboardBuilder()
    for s in subscriptions:
        builder.button(
            text=f"{bell(bool(s.notifications))} {t('btn_group', group=s.group)}",
            callback_data=GroupCallback(group=s.group),
        )
    builder.button(text=t("btn_add_group"), callback_data=NavCallback(page=Page.ADD))
    builder.button(text=t("btn_language"), callback_data=NavCallback(page=Page.LANGUAGE))
    # Groups two per row, then "add" and "language" on rows of their own.
    pairs, odd = divmod(len(subscriptions), 2)
    builder.adjust(*[2] * pairs, *[1] * odd, 1, 1)
    return t("menu" if subscriptions else "menu_empty"), builder.as_markup()


def add_screen(t: Translator, tracked: set[str]) -> Screen:
    builder = InlineKeyboardBuilder()
    for group in GROUPS:
        label = f"✅ {group}" if group in tracked else group
        builder.button(text=label, callback_data=GroupCallback(group=group))
    back_button(builder, t)
    builder.adjust(*[4] * (len(GROUPS) // 4), 1)
    return t("choose_group"), builder.as_markup()


async def schedule_text(t: Translator, group: str, schedule_storage: ScheduleStorage) -> str:
    today = kyiv_now().date()
    days = (await schedule_storage.load_all()).get(group, {})
    upcoming = {day: slots for day, slots in days.items() if day >= today}
    if not upcoming:
        return "\n\n".join([t("group_header", group=group), t("schedule_unknown")])
    return format_schedule(t, group, upcoming)


async def group_screen(
    t: Translator, subscription: Subscription, schedule_storage: ScheduleStorage
) -> Screen:
    group = subscription.group
    builder = InlineKeyboardBuilder()
    for notification in Notification:
        on = notification in subscription.notifications
        builder.button(
            text=f"{bell(on)} {t(f'notify_{notification}')}",
            callback_data=ToggleCallback(group=group, notification=notification),
        )
    builder.button(text=t("btn_remove"), callback_data=RemoveCallback(group=group))
    back_button(builder, t)
    builder.adjust(1)
    text = "\n\n".join([await schedule_text(t, group, schedule_storage), t("card_hint")])
    return text, builder.as_markup()


def language_screen(t: Translator) -> Screen:
    builder = InlineKeyboardBuilder()
    for locale, name in LANGUAGE_NAMES.items():
        label = f"✅ {name}" if locale == t.locale else name
        builder.button(text=label, callback_data=LanguageCallback(locale=locale))
    back_button(builder, t)
    builder.adjust(1)
    return t("choose_language"), builder.as_markup()
