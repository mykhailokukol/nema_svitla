from aiogram import Router

from bot.handlers import common

router = Router(name="root")
router.include_routers(common.router)
