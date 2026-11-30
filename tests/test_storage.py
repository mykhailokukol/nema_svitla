from pathlib import Path

from bot.i18n import Locale
from bot.storage import SqliteLanguageStorage


async def test_unknown_user_has_no_language(storage: SqliteLanguageStorage) -> None:
    assert await storage.get(1) is None


async def test_set_then_overwrite(storage: SqliteLanguageStorage) -> None:
    await storage.set(1, Locale.EN)
    await storage.set(1, Locale.RU)
    assert await storage.get(1) == Locale.RU


async def test_persists_across_connections(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "bot.sqlite3"
    async with SqliteLanguageStorage.open(path) as storage:
        await storage.set(1, Locale.EN)
    async with SqliteLanguageStorage.open(path) as storage:
        assert await storage.get(1) == Locale.EN


async def test_unsupported_saved_language_is_ignored(storage: SqliteLanguageStorage) -> None:
    await storage._db.execute("INSERT INTO users (user_id, language) VALUES (1, 'xx')")
    assert await storage.get(1) is None
