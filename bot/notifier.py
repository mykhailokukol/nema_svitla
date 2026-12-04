import logging
from collections import defaultdict

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError

from bot.formatting import format_update, mention
from bot.i18n import TRANSLATORS, Locale
from bot.services.outages import Event, GroupUpdate, filter_update
from bot.storage.language import LanguageStorage, user_locale
from bot.storage.subscriptions import Subscription, SubscriptionStorage

logger = logging.getLogger(__name__)

# chat, group, language, and what is left of the update after the subscriber's settings
type MessageKey = tuple[int, str, Locale, tuple[Event, ...], bool]


class OutageNotifier:
    """Sends outage updates: one message per chat, group and language.

    In group chats, everyone the message is about is mentioned.
    """

    def __init__(
        self, bot: Bot, subscriptions: SubscriptionStorage, languages: LanguageStorage
    ) -> None:
        self._bot = bot
        self._subscriptions = subscriptions
        self._languages = languages

    async def notify(self, updates: dict[str, GroupUpdate]) -> None:
        # Subscribers who would get the same message share one.
        recipients: dict[MessageKey, list[Subscription]] = defaultdict(list)
        updates_for: dict[MessageKey, GroupUpdate] = {}
        for s in await self._subscriptions.all():
            if s.group not in updates:
                continue
            update = filter_update(updates[s.group], s.notifications)
            if not update:
                continue
            locale = await user_locale(self._languages, s.user_id, s.language_code)
            key = (s.chat_id, s.group, locale, update.events, bool(update.changed))
            recipients[key].append(s)
            updates_for[key] = update

        for key, subscriptions in recipients.items():
            chat_id, group, locale, *_ = key
            text = format_update(TRANSLATORS[locale], group, updates_for[key])
            if not subscriptions[0].is_private:
                text = " ".join(mention(s) for s in subscriptions) + "\n" + text
            await self._send(chat_id, text)

    async def _send(self, chat_id: int, text: str) -> None:
        try:
            await self._bot.send_message(chat_id, text)
        except TelegramForbiddenError:
            logger.info("Bot was blocked or removed from chat %s, unsubscribing it", chat_id)
            await self._subscriptions.delete_chat(chat_id)
        except TelegramAPIError:
            logger.exception("Failed to notify chat %s", chat_id)
