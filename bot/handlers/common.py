from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

from bot.commands import help_text
from bot.i18n import Translator

router = Router(name=__name__)


@router.message(CommandStart())
async def cmd_start(message: Message, t: Translator) -> None:
    name = message.from_user.full_name if message.from_user else t("anonymous")
    await message.answer(t("start", name=name))


@router.message(Command("help"))
async def cmd_help(message: Message, t: Translator) -> None:
    await message.answer(help_text(t))
