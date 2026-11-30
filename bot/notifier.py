import logging
from collections import defaultdict

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError

from bot.formatting import format_update, mention
from bot.i18n import TRANSLATORS, Locale
from bot.services.outages import GroupUpdate
from bot.storage.language import LanguageStorage, user_locale
from bot.storage.subscriptions import Subscription, SubscriptionStorage

logger = logging.getLogger(__name__)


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
        recipients: dict[tuple[int, str, Locale], list[Subscription]] = defaultdict(list)
        for subscription in await self._subscriptions.all():
            if subscription.group in updates:
                locale = await user_locale(
                    self._languages, subscription.user_id, subscription.language_code
                )
                recipients[(subscription.chat_id, subscription.group, locale)].append(subscription)

        for (chat_id, group, locale), subscriptions in recipients.items():
            text = format_update(TRANSLATORS[locale], group, updates[group])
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
