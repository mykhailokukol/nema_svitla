"""Single source of truth for bot commands: the Telegram menu and /help are both built from it."""

from aiogram import Bot
from aiogram.types import BotCommand

from bot.i18n import DEFAULT_LOCALE, TRANSLATORS, Locale, Translator

COMMANDS = ("start", "help")


def bot_commands(t: Translator) -> list[BotCommand]:
    return [BotCommand(command=name, description=t(f"cmd_{name}")) for name in COMMANDS]


def help_text(t: Translator) -> str:
    return "\n".join(f"/{name} — {t(f'cmd_{name}')}" for name in COMMANDS)


async def setup_commands(bot: Bot) -> None:
    """Register the command menu per language; users of other languages get the default."""
    await bot.set_my_commands(bot_commands(TRANSLATORS[DEFAULT_LOCALE]))
    for locale in Locale:
        await bot.set_my_commands(bot_commands(TRANSLATORS[locale]), language_code=locale)
