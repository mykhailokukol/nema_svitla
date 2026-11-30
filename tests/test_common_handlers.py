from types import SimpleNamespace
from unittest.mock import AsyncMock

from bot.commands import help_text
from bot.handlers.common import cmd_help, cmd_start
from bot.i18n import TRANSLATORS, Locale

EN = TRANSLATORS[Locale.EN]


def make_message(full_name: str | None = "Ada <Lovelace>") -> AsyncMock:
    message = AsyncMock()
    message.from_user = SimpleNamespace(full_name=full_name) if full_name else None
    return message


async def test_start_greets_user_by_escaped_name() -> None:
    message = make_message()
    await cmd_start(message, EN)
    message.answer.assert_awaited_once_with(
        "Hi, <b>Ada &lt;Lovelace&gt;</b>! Send /help to see what I can do."
    )


async def test_start_without_user() -> None:
    message = make_message(full_name=None)
    await cmd_start(message, EN)
    message.answer.assert_awaited_once_with(EN("start", name=EN("anonymous")))


async def test_help() -> None:
    message = make_message()
    await cmd_help(message, EN)
    message.answer.assert_awaited_once_with(help_text(EN))
