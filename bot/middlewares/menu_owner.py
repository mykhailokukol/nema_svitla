from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.enums import ChatType
from aiogram.types import CallbackQuery, Message, TelegramObject

from bot.i18n import Translator


class MenuOwnerMiddleware(BaseMiddleware):
    """In group chats, only the user who opened a menu can press its buttons.

    The bot sends a group chat's menu as a reply to that user's /start, so the replied-to
    message tells whose menu it is.
    """

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if isinstance(event, CallbackQuery) and not self._is_owner(event):
            t: Translator = data["t"]
            await event.answer(t("not_your_menu"), show_alert=True)
            return None
        return await handler(event, data)

    @staticmethod
    def _is_owner(query: CallbackQuery) -> bool:
        message = query.message
        if not isinstance(message, Message) or message.chat.type == ChatType.PRIVATE:
            return True
        replied = message.reply_to_message
        owner = replied.from_user if replied else None
        return owner is None or owner.id == query.from_user.id
