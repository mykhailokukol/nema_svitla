from types import SimpleNamespace
from unittest.mock import AsyncMock

from bot import texts
from bot.handlers.common import cmd_help, cmd_start


def make_message(full_name: str | None = "Ada <Lovelace>") -> AsyncMock:
    message = AsyncMock()
    message.from_user = SimpleNamespace(full_name=full_name) if full_name else None
    return message


async def test_start_greets_user_by_escaped_name() -> None:
    message = make_message()
    await cmd_start(message)
    message.answer.assert_awaited_once_with(
        "Hi, <b>Ada &lt;Lovelace&gt;</b>! Send /help to see what I can do."
    )


async def test_start_without_user() -> None:
    message = make_message(full_name=None)
    await cmd_start(message)
    message.answer.assert_awaited_once_with(texts.start("there"))


async def test_help() -> None:
    message = make_message()
    await cmd_help(message)
    message.answer.assert_awaited_once_with(texts.HELP)
