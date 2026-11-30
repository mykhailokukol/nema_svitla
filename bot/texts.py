"""All user-facing message texts live here (HTML parse mode)."""

from html import escape


def start(name: str) -> str:
    return f"Hi, <b>{escape(name)}</b>! Send /help to see what I can do."


HELP = "/start - greeting\n/help - this message"
