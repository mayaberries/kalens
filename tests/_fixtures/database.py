"""
The database that doesn't roll back, for the tests that need real concurrency.

WHY A SECOND DATABASE
The reference host opens its `Database` with `force_rollback=True`, so every
query in a test shares one connection and `databases` serialises them. Two
requests under `asyncio.gather` then never overlap in PostgreSQL, and a race
test passes without a race. `committing_db` has its own pool: each task gets
its own connection and really commits.

Mark a test that uses it `@pytest.mark.commits`, and build what it tests with
`committing_db`, not with the app's `db`.
"""
from contextlib import asynccontextmanager
from typing import AsyncIterator

import pytest_asyncio
from databases import Database


async def _truncate_everything(db: Database) -> None:
    """Every table except Alembic's version tables: the schema stays migrated."""
    tables = await db.fetch_all(
        "SELECT quote_ident(tablename) AS name FROM pg_tables "
        "WHERE schemaname = 'public' AND tablename NOT LIKE '%alembic_version'"
    )
    names = ", ".join(t["name"] for t in tables)
    await db.execute(f"TRUNCATE {names} RESTART IDENTITY CASCADE")


@asynccontextmanager
async def committing_database(database_url: str) -> AsyncIterator[Database]:
    async with Database(database_url, min_size=2, max_size=10) as db:
        try:
            yield db
        finally:
            await _truncate_everything(db)


@pytest_asyncio.fixture
async def committing_db(migrated_database: str) -> AsyncIterator[Database]:
    async with committing_database(migrated_database) as db:
        yield db
