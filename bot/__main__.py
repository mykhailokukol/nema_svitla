import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from bot.commands import setup_commands
from bot.config import Settings
from bot.handlers import router
from bot.middlewares.i18n import I18nMiddleware


def create_dispatcher() -> Dispatcher:
    dispatcher = Dispatcher()
    dispatcher.update.outer_middleware(I18nMiddleware())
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
    await create_dispatcher().start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
