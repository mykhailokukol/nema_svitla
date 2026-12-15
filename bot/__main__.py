import asyncio
import contextlib
import logging

import aiohttp
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from bot.commands import setup_commands
from bot.config import Settings
from bot.dtek.client import OutageDataClient
from bot.handlers import router
from bot.middlewares.i18n import I18nMiddleware
from bot.monitor import monitor_outages
from bot.notifier import OutageNotifier
from bot.services.outages import OutageService, ScheduleStorage
from bot.storage.database import open_database
from bot.storage.language import LanguageStorage, SqliteLanguageStorage
from bot.storage.schedules import SqliteScheduleStorage
from bot.storage.settings import SettingsStorage, SqliteSettingsStorage
from bot.storage.subscriptions import SqliteSubscriptionStorage, SubscriptionStorage


def create_dispatcher(
    language_storage: LanguageStorage,
    subscription_storage: SubscriptionStorage,
    schedule_storage: ScheduleStorage,
    settings_storage: SettingsStorage,
) -> Dispatcher:
    # Workflow data kwargs are injected into handlers by parameter name.
    dispatcher = Dispatcher(
        language_storage=language_storage,
        subscription_storage=subscription_storage,
        schedule_storage=schedule_storage,
        settings_storage=settings_storage,
    )
    dispatcher.update.outer_middleware(I18nMiddleware(language_storage))
    dispatcher.include_router(router)
    dispatcher.startup.register(setup_commands)
    return dispatcher


async def main() -> None:
    settings = Settings()
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    bot = Bot(
        token=settings.bot_token.get_secret_value(),
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    async with open_database(settings.database_path) as db, aiohttp.ClientSession() as http:
        languages = SqliteLanguageStorage(db)
        subscriptions = SqliteSubscriptionStorage(db)
        schedules = SqliteScheduleStorage(db)
        user_settings = SqliteSettingsStorage(db)

        service = OutageService(OutageDataClient(http), schedules)
        notifier = OutageNotifier(bot, subscriptions, languages, user_settings, schedules)
        monitor = asyncio.create_task(monitor_outages(service, notifier.notify))
        try:
            await create_dispatcher(
                languages, subscriptions, schedules, user_settings
            ).start_polling(bot)
        finally:
            monitor.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await monitor


if __name__ == "__main__":
    asyncio.run(main())
