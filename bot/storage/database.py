from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite

# No migration tool: tables are created if missing, and the few one-off data moves
# are in MIGRATIONS below. Each must be safe to run on every start.
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id  INTEGER PRIMARY KEY,
    language TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS user_settings (
    user_id       INTEGER PRIMARY KEY,
    style         TEXT NOT NULL,    -- ScheduleStyle value
    announcements INTEGER NOT NULL  -- 0/1
);
CREATE TABLE IF NOT EXISTS group_subscriptions (
    chat_id       INTEGER NOT NULL,
    user_id       INTEGER NOT NULL,
    outage_group  TEXT NOT NULL,
    full_name     TEXT NOT NULL,
    username      TEXT,
    language_code TEXT,
    notifications TEXT NOT NULL,  -- comma-separated Notification values; '' = all off
    PRIMARY KEY (chat_id, user_id, outage_group)
);
CREATE TABLE IF NOT EXISTS schedules (
    outage_group TEXT NOT NULL,
    day          TEXT NOT NULL,  -- ISO date
    slots        TEXT NOT NULL,  -- comma-separated Slot values
    PRIMARY KEY (outage_group, day)
);
CREATE TABLE IF NOT EXISTS announcement (
    id   INTEGER PRIMARY KEY CHECK (id = 1),  -- a single row
    text TEXT NOT NULL
);
"""

# The first version allowed one group per (chat, user), in the `subscriptions` table.
# Move those rows over with every notification enabled, then drop the old table.
MIGRATE_SINGLE_GROUP = """
BEGIN;
INSERT OR IGNORE INTO group_subscriptions
    (chat_id, user_id, outage_group, full_name, username, language_code, notifications)
SELECT chat_id, user_id, outage_group, full_name, username, language_code, 'changes,now,soon'
FROM subscriptions;
DROP TABLE subscriptions;
COMMIT;
"""


async def _table_exists(db: aiosqlite.Connection, name: str) -> bool:
    async with db.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
    ) as cursor:
        return await cursor.fetchone() is not None


@asynccontextmanager
async def open_database(path: Path) -> AsyncIterator[aiosqlite.Connection]:
    path.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(path) as db:
        await db.executescript(SCHEMA)
        if await _table_exists(db, "subscriptions"):
            await db.executescript(MIGRATE_SINGLE_GROUP)
        await db.commit()
        yield db
