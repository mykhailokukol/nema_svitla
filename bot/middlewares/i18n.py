from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, User

from bot.i18n import TRANSLATORS, resolve_locale


class I18nMiddleware(BaseMiddleware):
    """Injects `t: Translator` into handler data, based on the user's Telegram language."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user: User | None = data.get("event_from_user")
        data["t"] = TRANSLATORS[resolve_locale(user.language_code if user else None)]
        return await handler(event, data)
