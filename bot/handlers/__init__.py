from aiogram import Router

from bot.handlers import common, language, outages

router = Router(name="root")
router.include_routers(common.router, language.router, outages.router)
