"""Every screen of the button UI: its text, its keyboard, and the callback data the buttons send."""

from enum import StrEnum
from typing import NamedTuple

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.dial import render_schedule
from bot.dtek.models import GROUPS, kyiv_now
from bot.formatting import announcement_section, format_schedule
from bot.i18n import LANGUAGE_NAMES, Locale, Translator
from bot.services.outages import Notification, ScheduleStorage
from bot.storage.settings import ScheduleStyle, UserSettings
from bot.storage.subscriptions import Subscription


class Screen(NamedTuple):
    text: str
    markup: InlineKeyboardMarkup
    photo: bytes | None = None  # a PNG shown above the text, which is then its caption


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


class StyleCallback(CallbackData, prefix="sty"):
    """Switch the user's schedule style; pressed on the card of `group`."""

    group: str
    style: ScheduleStyle


class AnnouncementsCallback(CallbackData, prefix="ann"):
    """Turn DTEK announcements on or off for the user; pressed on the card of `group`."""

    group: str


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
    return Screen(t("menu" if subscriptions else "menu_empty"), builder.as_markup())


def add_screen(t: Translator, tracked: set[str]) -> Screen:
    builder = InlineKeyboardBuilder()
    for group in GROUPS:
        label = f"✅ {group}" if group in tracked else group
        builder.button(text=label, callback_data=GroupCallback(group=group))
    back_button(builder, t)
    builder.adjust(*[4] * (len(GROUPS) // 4), 1)
    return Screen(t("choose_group"), builder.as_markup())


async def schedule_view(
    t: Translator, group: str, style: ScheduleStyle, schedule_storage: ScheduleStorage
) -> tuple[str, bytes | None]:
    """The group's schedule from today on: its text, and its dials if the user wants those."""
    now = kyiv_now()
    days = (await schedule_storage.load_all()).get(group, {})
    upcoming = {day: slots for day, slots in days.items() if day >= now.date()}
    if not upcoming:
        return "\n\n".join([t("group_header", group=group), t("schedule_unknown")]), None
    hours = style.dial_hours
    photo = render_schedule(upcoming, now, hours) if hours else None
    return format_schedule(t, group, upcoming, style), photo


async def group_screen(
    t: Translator,
    subscription: Subscription,
    settings: UserSettings,
    schedule_storage: ScheduleStorage,
) -> Screen:
    group = subscription.group
    builder = InlineKeyboardBuilder()
    for notification in Notification:
        on = notification in subscription.notifications
        builder.button(
            text=f"{bell(on)} {t(f'notify_{notification}')}",
            callback_data=ToggleCallback(group=group, notification=notification),
        )
    # The user's own settings, the same for every group: shown on the card for easy reach.
    builder.button(
        text=f"{bell(settings.announcements)} {t('btn_announcements')}",
        callback_data=AnnouncementsCallback(group=group),
    )
    style = settings.style
    for other in ScheduleStyle:
        if other != style:
            builder.button(
                text=t(f"btn_style_{other}"), callback_data=StyleCallback(group=group, style=other)
            )
    builder.button(text=t("btn_remove"), callback_data=RemoveCallback(group=group))
    back_button(builder, t)
    builder.adjust(1)
    schedule, photo = await schedule_view(t, group, style, schedule_storage)
    announcement = await schedule_storage.load_announcement() if settings.announcements else ""
    text = "\n\n".join([schedule, *announcement_section(t, announcement), t("card_hint")])
    return Screen(text, builder.as_markup(), photo)


def language_screen(t: Translator) -> Screen:
    builder = InlineKeyboardBuilder()
    for locale, name in LANGUAGE_NAMES.items():
        label = f"✅ {name}" if locale == t.locale else name
        builder.button(text=label, callback_data=LanguageCallback(locale=locale))
    back_button(builder, t)
    builder.adjust(1)
    return Screen(t("choose_language"), builder.as_markup())
