"""Lightweight dict-based i18n. Add a language by adding a locale module and a `Locale` member."""

from enum import StrEnum
from html import escape

from bot.i18n.locales import en, ru, uk


class Locale(StrEnum):
    UK = "uk"
    EN = "en"
    RU = "ru"


DEFAULT_LOCALE = Locale.UK

# Each language is shown in its own name, regardless of the current locale.
LANGUAGE_NAMES: dict[Locale, str] = {
    Locale.UK: "Українська",
    Locale.EN: "English",
    Locale.RU: "Русский",
}

MESSAGES: dict[Locale, dict[str, str]] = {
    Locale.UK: uk.MESSAGES,
    Locale.EN: en.MESSAGES,
    Locale.RU: ru.MESSAGES,
}


def resolve_locale(language_code: str | None) -> Locale:
    """Map a Telegram language code (e.g. "en-US") to a supported locale."""
    if not language_code:
        return DEFAULT_LOCALE
    try:
        return Locale(language_code.split("-")[0].lower())
    except ValueError:
        return DEFAULT_LOCALE


class Translator:
    """Formats a locale's message by key. Arguments are HTML-escaped (bot uses HTML parse mode)."""

    def __init__(self, locale: Locale) -> None:
        self.locale = locale
        self._messages = MESSAGES[locale]

    def __call__(self, key: str, **kwargs: object) -> str:
        return self._messages[key].format(**{k: escape(str(v)) for k, v in kwargs.items()})


TRANSLATORS: dict[Locale, Translator] = {locale: Translator(locale) for locale in Locale}
