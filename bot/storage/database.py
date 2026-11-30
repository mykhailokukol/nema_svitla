from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite

# No migration tool: tables are only ever created, never altered.
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id  INTEGER PRIMARY KEY,
    language TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS subscriptions (
    chat_id       INTEGER NOT NULL,
    user_id       INTEGER NOT NULL,
    outage_group  TEXT NOT NULL,
    full_name     TEXT NOT NULL,
    username      TEXT,
    language_code TEXT,
    PRIMARY KEY (chat_id, user_id)
);
CREATE TABLE IF NOT EXISTS schedules (
    outage_group TEXT NOT NULL,
    day          TEXT NOT NULL,  -- ISO date
    slots        TEXT NOT NULL,  -- comma-separated Slot values
    PRIMARY KEY (outage_group, day)
);
"""


@asynccontextmanager
async def open_database(path: Path) -> AsyncIterator[aiosqlite.Connection]:
    path.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(path) as db:
        await db.executescript(SCHEMA)
        await db.commit()
        yield db
