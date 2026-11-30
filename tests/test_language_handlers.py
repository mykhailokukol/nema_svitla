from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.types import BotCommandScopeChat, Message

from bot.handlers.language import LanguageCallback, cmd_language, language_keyboard, set_language
from bot.i18n import LANGUAGE_NAMES, TRANSLATORS, Locale
from bot.storage.language import SqliteLanguageStorage


def test_keyboard_lists_all_languages_and_marks_current() -> None:
    buttons = [row[0] for row in language_keyboard(Locale.EN).inline_keyboard]
    assert [b.text for b in buttons] == ["Українська", "✅ English", "Русский"]
    assert [LanguageCallback.unpack(b.callback_data).locale for b in buttons] == list(
        LANGUAGE_NAMES
    )


async def test_cmd_language_shows_picker() -> None:
    message = AsyncMock()
    t = TRANSLATORS[Locale.UK]
    await cmd_language(message, t)
    message.answer.assert_awaited_once_with(
        t("choose_language"), reply_markup=language_keyboard(Locale.UK)
    )


async def test_set_language_saves_and_replies_in_new_language(
    language_storage: SqliteLanguageStorage,
) -> None:
    message = AsyncMock(spec=Message)
    message.edit_text = AsyncMock()  # aiogram returns an awaitable, not a coroutine function
    query = AsyncMock(from_user=SimpleNamespace(id=42), message=message)
    bot = AsyncMock()

    await set_language(query, LanguageCallback(locale=Locale.EN), bot, language_storage)

    assert await language_storage.get(42) == Locale.EN
    message.edit_text.assert_awaited_once_with(TRANSLATORS[Locale.EN]("language_changed"))
    assert bot.set_my_commands.await_args.kwargs["scope"] == BotCommandScopeChat(chat_id=42)
    query.answer.assert_awaited_once()
