from aiogram import Router

from bot.handlers import menu

router = Router(name="root")
router.include_routers(menu.router)
