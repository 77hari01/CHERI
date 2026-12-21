from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "cheri.db"
MIGRATIONS = Path(__file__).parent / "migrations"


@asynccontextmanager
async def get_db():
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("PRAGMA foreign_keys=ON")
        yield db


async def migrate():
    DB_PATH.parent.mkdir(exist_ok=True)
    async with get_db() as db:
        await db.execute("PRAGMA journal_mode=WAL")
        await db.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY)")
        done = {r["name"] for r in await db.execute_fetchall("SELECT name FROM schema_migrations")}
        for f in sorted(MIGRATIONS.glob("*.sql")):
            if f.name not in done:
                await db.executescript(f.read_text(encoding="utf-8"))
                await db.execute("INSERT INTO schema_migrations(name) VALUES (?)", (f.name,))
                print("applied migration", f.name)
        await db.commit()