from aiogram import Bot, Router
from aiogram.filters import Command
from aiogram.filters.callback_data import CallbackData
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.commands import set_chat_commands
from bot.i18n import LANGUAGE_NAMES, TRANSLATORS, Locale, Translator
from bot.storage.language import LanguageStorage

router = Router(name=__name__)


class LanguageCallback(CallbackData, prefix="lang"):
    locale: Locale


def language_keyboard(current: Locale) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for locale, name in LANGUAGE_NAMES.items():
        label = f"✅ {name}" if locale == current else name
        builder.button(text=label, callback_data=LanguageCallback(locale=locale))
    builder.adjust(1)
    return builder.as_markup()


@router.message(Command("language"))
async def cmd_language(message: Message, t: Translator) -> None:
    await message.answer(t("choose_language"), reply_markup=language_keyboard(t.locale))


@router.callback_query(LanguageCallback.filter())
async def set_language(
    query: CallbackQuery,
    callback_data: LanguageCallback,
    bot: Bot,
    language_storage: LanguageStorage,
) -> None:
    locale = callback_data.locale
    t = TRANSLATORS[locale]  # reply in the newly chosen language
    await language_storage.set(query.from_user.id, locale)
    await set_chat_commands(bot, query.from_user.id, t)
    if isinstance(query.message, Message):
        await query.message.edit_text(t("language_changed"))
    await query.answer()
