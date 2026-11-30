import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from bot.commands import setup_commands
from bot.config import Settings
from bot.handlers import router
from bot.middlewares.i18n import I18nMiddleware
from bot.storage.database import open_database
from bot.storage.language import LanguageStorage, SqliteLanguageStorage


def create_dispatcher(language_storage: LanguageStorage) -> Dispatcher:
    # Workflow data kwargs are injected into handlers by name.
    dispatcher = Dispatcher(language_storage=language_storage)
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
    async with open_database(settings.database_path) as db:
        await create_dispatcher(SqliteLanguageStorage(db)).start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
