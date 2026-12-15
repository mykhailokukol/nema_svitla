from datetime import datetime
from string import Formatter
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram import Bot, Router
from aiogram.types import Chat, Message, Update, User

from bot.__main__ import create_dispatcher
from bot.commands import COMMANDS, bot_commands
from bot.i18n import DEFAULT_LOCALE, MESSAGES, TRANSLATORS, Locale, resolve_locale
from bot.middlewares.i18n import I18nMiddleware
from bot.storage.language import SqliteLanguageStorage
from bot.storage.schedules import SqliteScheduleStorage
from bot.storage.settings import SqliteSettingsStorage
from bot.storage.subscriptions import SqliteSubscriptionStorage


@pytest.mark.parametrize(
    ("language_code", "expected"),
    [
        ("uk", Locale.UK),
        ("en", Locale.EN),
        ("en-US", Locale.EN),
        ("RU", Locale.RU),
        ("de", DEFAULT_LOCALE),
        ("", DEFAULT_LOCALE),
        (None, DEFAULT_LOCALE),
    ],
)
def test_resolve_locale(language_code: str | None, expected: Locale) -> None:
    assert resolve_locale(language_code) == expected


def test_default_locale_is_ukrainian() -> None:
    assert DEFAULT_LOCALE == Locale.UK


def _placeholders(template: str) -> set[str]:
    return {field for _, field, _, _ in Formatter().parse(template) if field}


@pytest.mark.parametrize("locale", list(Locale))
def test_locale_matches_default_keys_and_placeholders(locale: Locale) -> None:
    default, messages = MESSAGES[DEFAULT_LOCALE], MESSAGES[locale]
    assert messages.keys() == default.keys()
    for key, template in default.items():
        assert _placeholders(messages[key]) == _placeholders(template), key


@pytest.mark.parametrize("locale", list(Locale))
def test_every_command_has_description(locale: Locale) -> None:
    commands = bot_commands(TRANSLATORS[locale])
    assert [c.command for c in commands] == list(COMMANDS)
    assert all(c.description for c in commands)


def test_translator_escapes_arguments() -> None:
    assert "&lt;b&gt;" in TRANSLATORS[Locale.EN]("start", name="<b>")


@pytest.mark.parametrize(
    ("user", "saved", "expected"),
    [
        (SimpleNamespace(id=1, language_code="ru"), None, Locale.RU),
        (SimpleNamespace(id=1, language_code="fr"), None, DEFAULT_LOCALE),
        (SimpleNamespace(id=1, language_code="ru"), Locale.EN, Locale.EN),
        (None, None, DEFAULT_LOCALE),
    ],
)
async def test_middleware_prefers_saved_language(
    language_storage: SqliteLanguageStorage, user: object, saved: Locale | None, expected: Locale
) -> None:
    if saved:
        await language_storage.set(1, saved)
    handler = AsyncMock()
    data: dict[str, object] = {"event_from_user": user}
    await I18nMiddleware(language_storage)(handler, object(), data)
    assert data["t"] is TRANSLATORS[expected]
    handler.assert_awaited_once()


def _update(language_code: str, user_id: int = 1) -> Update:
    return Update(
        update_id=1,
        message=Message(
            message_id=1,
            date=datetime.now(),
            # A group chat: in private chats the menu router answers any text itself.
            chat=Chat(id=-1, type="supergroup"),
            from_user=User(id=user_id, is_bot=False, first_name="Ada", language_code=language_code),
            text="not a command",
        ),
    )


async def test_dispatcher_wires_translator_from_user_language(
    language_storage: SqliteLanguageStorage,
    subscription_storage: SqliteSubscriptionStorage,
    schedule_storage: SqliteScheduleStorage,
    settings_storage: SqliteSettingsStorage,
) -> None:
    # Routers are module-level singletons and attach to one dispatcher only: build it once.
    seen: list[object] = []
    probe = Router()

    @probe.message()
    async def capture(message: Message, t: object) -> None:
        seen.append(t)

    await language_storage.set(2, Locale.RU)  # saved choice beats Telegram language
    dispatcher = create_dispatcher(
        language_storage, subscription_storage, schedule_storage, settings_storage
    )
    dispatcher.include_router(probe)
    bot = Bot("123:abc")
    for language_code in ("en", "ru", "de"):
        await dispatcher.feed_update(bot, _update(language_code))
    await dispatcher.feed_update(bot, _update("en", user_id=2))

    assert seen == [
        TRANSLATORS[Locale.EN],
        TRANSLATORS[Locale.RU],
        TRANSLATORS[Locale.UK],
        TRANSLATORS[Locale.RU],
    ]
