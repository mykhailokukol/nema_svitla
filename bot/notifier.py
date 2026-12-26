import logging
from collections import defaultdict
from typing import Protocol

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError
from aiogram.types import BufferedInputFile

from bot.dial import render_schedule
from bot.dtek.models import kyiv_now
from bot.formatting import announcement_section, format_update, mention
from bot.i18n import TRANSLATORS, Locale
from bot.services.outages import Event, GroupUpdate, filter_update
from bot.storage.language import LanguageStorage, user_locale
from bot.storage.settings import ScheduleStyle, SettingsStorage
from bot.storage.subscriptions import Subscription, SubscriptionStorage

logger = logging.getLogger(__name__)

# chat, group, language, schedule style, whether to add DTEK's announcement,
# and what is left of the update after the subscription's settings
type MessageKey = tuple[int, str, Locale, ScheduleStyle, bool, tuple[Event, ...], bool]

CAPTION_LIMIT = 1024  # Telegram's limit for a photo's caption


class AnnouncementSource(Protocol):
    async def load_announcement(self) -> str: ...


class OutageNotifier:
    """Sends outage updates: one message per chat, group, language and user settings.

    In group chats, everyone the message is about is mentioned.
    """

    def __init__(
        self,
        bot: Bot,
        subscriptions: SubscriptionStorage,
        languages: LanguageStorage,
        settings: SettingsStorage,
        announcements: AnnouncementSource,
    ) -> None:
        self._bot = bot
        self._subscriptions = subscriptions
        self._languages = languages
        self._settings = settings
        self._announcements = announcements

    async def notify(self, updates: dict[str, GroupUpdate]) -> None:
        announcement = await self._announcements.load_announcement()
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
            settings = await self._settings.get(s.user_id)
            # The style only matters when there is a schedule to show.
            style = settings.style if update.changed else ScheduleStyle.TEXT
            announce = settings.announcements and bool(announcement)
            key = (s.chat_id, s.group, locale, style, announce, update.events, bool(update.changed))
            recipients[key].append(s)
            updates_for[key] = update

        dials: dict[tuple[str, int], bytes] = {}  # changed days, drawn once for all chats
        for key, subscriptions in recipients.items():
            chat_id, group, locale, style, announce, *_ = key
            t = TRANSLATORS[locale]
            update = updates_for[key]
            sections = [format_update(t, group, update, style)]
            if announce:
                sections += announcement_section(t, announcement)
            text = "\n\n".join(sections)
            if not subscriptions[0].is_private:
                text = " ".join(mention(s) for s in subscriptions) + "\n" + text
            photo = None
            if hours := style.dial_hours:
                if (group, hours) not in dials:
                    dials[group, hours] = render_schedule(update.changed, kyiv_now(), hours)
                photo = dials[group, hours]
            await self._send(chat_id, text, photo)

    async def _send(self, chat_id: int, text: str, photo: bytes | None = None) -> None:
        try:
            if photo is None:
                await self._bot.send_message(chat_id, text)
                return
            file = BufferedInputFile(photo, filename="schedule.png")
            if len(text) <= CAPTION_LIMIT:
                await self._bot.send_photo(chat_id, file, caption=text)
            else:  # e.g. a group chat with many mentions
                await self._bot.send_photo(chat_id, file)
                await self._bot.send_message(chat_id, text)
        except TelegramForbiddenError:
            logger.info("Bot was blocked or removed from chat %s, unsubscribing it", chat_id)
            await self._subscriptions.delete_chat(chat_id)
        except TelegramAPIError:
            logger.exception("Failed to notify chat %s", chat_id)
