from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, User

from bot.i18n import TRANSLATORS, Locale, resolve_locale
from bot.storage.language import LanguageStorage, user_locale


class I18nMiddleware(BaseMiddleware):
    """Injects `t: Translator`: the user's saved language, else their Telegram language."""

    def __init__(self, storage: LanguageStorage) -> None:
        self._storage = storage

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user: User | None = data.get("event_from_user")
        data["t"] = TRANSLATORS[await self._locale_for(user)]
        return await handler(event, data)

    async def _locale_for(self, user: User | None) -> Locale:
        if user is None:
            return resolve_locale(None)
        return await user_locale(self._storage, user.id, user.language_code)
