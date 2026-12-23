"""
How this suite keeps tests apart: each one is rolled back, and the few that
need real concurrency commit through `committing_db`, which cleans up after
itself.
"""
import asyncio

import pytest
from asgi_lifespan import LifespanManager
from databases import Database

from tests._fixtures.database import committing_database
from tests._host.app import build_app
from tests._host.repositories import ClinicsRepository

pytestmark = pytest.mark.asyncio


async def clinic_names(database_url: str) -> list[str]:
    """What another connection sees, i.e. only what was really committed."""
    async with Database(database_url) as outside:
        return [r["name"] for r in await outside.fetch_all("SELECT name FROM clinics")]


@pytest.mark.test_id("PLT-006")
async def test_what_a_test_writes_is_rolled_back(migrated_database: str) -> None:
    # Enters its own lifespan rather than using `db`, to look at the database
    # after the point where a test's writes should be gone.
    app, _ = build_app(migrated_database)
    async with LifespanManager(app):
        db = app.state._db
        await ClinicsRepository(db).create_clinic(name="Rolled back")
        assert await db.fetch_val("SELECT count(*) FROM clinics WHERE name = 'Rolled back'") == 1

    assert "Rolled back" not in await clinic_names(migrated_database)


@pytest.mark.commits
@pytest.mark.test_id("PLT-007")
async def test_committing_db_gives_concurrent_tasks_their_own_connection(
    committing_db: Database,
) -> None:
    """Under `force_rollback` both tasks would share one connection, and a
    race test would pass without anything having raced."""
    both_inside = asyncio.Barrier(2)

    async def backend_pid() -> int:
        async with committing_db.transaction():
            pid = await committing_db.fetch_val("SELECT pg_backend_pid()")
            # Neither transaction can end until both are open.
            await asyncio.wait_for(both_inside.wait(), timeout=5)
            return pid

    first, second = await asyncio.gather(backend_pid(), backend_pid())
    assert first != second


@pytest.mark.commits
@pytest.mark.test_id("PLT-008")
async def test_committing_db_leaves_nothing_behind(migrated_database: str) -> None:
    async with committing_database(migrated_database) as db:
        await ClinicsRepository(db).create_clinic(name="Committed")
        assert "Committed" in await clinic_names(migrated_database)

    assert await clinic_names(migrated_database) == []
    async with Database(migrated_database) as outside:
        # Alembic's own table isn't test data: the schema stays migrated.
        assert await outside.fetch_val("SELECT count(*) FROM kalens_alembic_version") == 1
