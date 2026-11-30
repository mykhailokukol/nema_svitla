from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from bot.storage import SqliteLanguageStorage


@pytest.fixture
async def storage(tmp_path: Path) -> AsyncIterator[SqliteLanguageStorage]:
    async with SqliteLanguageStorage.open(tmp_path / "bot.sqlite3") as storage:
        yield storage
