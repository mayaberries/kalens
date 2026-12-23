# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

`kalens` is a standalone scheduling engine for FastAPI applications: appointments, weekly availability, and the public booking surface. It's a library, not an app, and it must not depend on or name any particular host application. The README's Scope section says what is in and out. It owns two tables (`appointments` and `clinic_availability`). Everything else (users, services, clinics/tenants, and the booking's *subject*, today a pet) belongs to the host. The host supplies those through `AppointmentsIntegration`. It ships as a pip package pinned to a git tag (`@v0.1.0`), not via PyPI.

Its first binding was a veterinary clinic, so the code still says `pet_id`, `clinic_id` and `get_pet_by_id`. Don't generalise names or behaviour in passing. `docs/adapting.md` explains the seams; the planned generalisations and their order are on the board (`PROJECTS/KALENS/ROADMAP.md` in `../board`), and none of them have been made yet. Each one is a breaking change to the contract or schema and gets its own change.

## Commands

```sh
make install          # .venv + editable install with [test] extras (Python >= 3.13)
make db-up            # Postgres 13 in its own container on port 5433
make test             # pytest -v against the reference host; ID=PLT-001 (or "PLT-001 PLT-002") runs only those cases
make lint             # compileall syntax check; there is no ruff/mypy
make verify           # lint + test
./verify.sh [ID …]    # definition of done: lint + only those test IDs (fails before running anything if an ID is on no test); no IDs = make verify
make db-down          # stop and drop the volume

.venv/bin/pytest tests/appointments/test_cancel.py::test_name -v   # single test
```

- Tests use **port 5433, never 5432** (the default, where an application DB is likely to be). Each session runs `DROP DATABASE ... WITH (FORCE)` on `KALENS_TEST_DB` (default `kalens_test`). Set the server with `KALENS_DATABASE_URL`.
- Dependency versions in `pyproject.toml` are pinned exactly, and hosts must match them. Move them deliberately with the suite green, never as a side effect of another change.

## Architecture

### The host contract (`integration.py`)

`AppointmentsIntegration` is a frozen dataclass with 16 fields: repository **classes** (instantiated per request with the shared `databases.Database`), FastAPI dependencies, keyword-called predicates, host models, and `Settings`. `docs/integration-contract.md` is the method-by-method checklist. `tests/_host/` is a complete reference implementation of it. Change all three together.

### Two resolution modes. This is the key thing to understand.

- **Repositories, models and the limiter** look up the host lazily through `get_integration()` / `get_settings()` at *call* time. That lets them stay plain module-level classes. The limiter also builds its storage and limits lazily for this reason.
- **Dependencies and routers can't do that.** FastAPI reads a function's signature when it's defined, and the host's callables appear in those signatures. So they're built by factories (`build_appointment_dependencies`, `build_*_router`) that `configure()` calls after installing the integration.

`configure()` returns an `AppointmentsModule`. Hosts must hold on to its `dependencies`. FastAPI caches dependencies per request by callable identity, so building them again would resolve the same appointment twice. `reset()` is for tests only.

### Injected models keep the OpenAPI schema the same

The library declares `AppointmentPublic.user/pet/service` loosely. The host passes a subclass that narrows them back to concrete types and is used as `response_model`. As a result, the emitted schema names the host's real types instead of `Any`. `coerce()` rebuilds host objects as the host's public model so InDB-only fields don't leak into responses. Route `name=` values are fixed because hosts build URLs with `app.url_path_for("appointments:create-appointment", ...)`. Route prefixes are chosen by the host.

### Data access

There's no ORM. Repositories run raw SQL through `databases`. Every appointment query uses the shared `APPOINTMENT_COLUMNS` list (`db/appointments.py`) because all of `AppointmentInDB`'s fields are Optional: a column missing from one SELECT silently reads back as `None`. Any new column must be added there. The double-booking check (`CHECK_OVERLAPPING_CONFIRMED_APPOINTMENT_QUERY`) joins `services` and scopes to `clinic_id`.

### Migrations

The library has its own Alembic chain in `src/kalens/migrations/` with its own version table, `kalens_alembic_version`. Hosts run `alembic -n kalens ...` as a separate step after their own migrations. FKs to the host tables are how the contract is enforced. The `migrations` directory has to ship inside the wheel because Alembic finds it by filesystem path. It lives under `src/kalens`, so `packages` already includes it; don't also force-include it, or every file lands in the wheel twice and hatchling rejects it. There's no `target_metadata`, so `--autogenerate` doesn't work and revisions are written by hand with `op`. Constraint and index names in `0001` are fixed so that a host with existing tables can `stamp head` instead of upgrading. Downgrade deliberately leaves `update_updated_at_column()` in place.

### Tests

`tests/conftest.py` mirrors the two-phase order a real host follows: host DDL first (`tests/_host/schema.py`), then the library's Alembic `upgrade head`. `configure()` runs again for every test. To test different `Settings`, override the `appts_settings` fixture (see `test_rate_limiting.py`); don't build a second app. The schema is created once per session, and each test is rolled back: the reference host opens its `Database` with `force_rollback=True`, so every query in a test shares one connection and one transaction. Times are explicit (`tomorrow()` in `tests/_helpers.py`, or spaced out by the test).

That single connection means `asyncio.gather` can't race. A test of a race uses `committing_db` (`tests/_fixtures/database.py`), which has its own pool, commits for real and truncates every table afterwards, and is marked `@pytest.mark.commits` (`pytest -m commits` or `-m "not commits"`). CI (`.github/workflows/tests.yml`) runs `./verify.sh` on every pull request.

## Behaviour that looks like a bug but isn't

These are pinned by tests and intentional (see `docs/adapting.md`):

- Overlap is checked only against `confirmed` appointments. Two `requested` appointments for the same slot can both succeed, and confirming one doesn't decline the other.
- A booking-authority mismatch returns **404, not 403**, so callers can't probe which subject ids exist.
- The FK delete rules are deliberately different: user → CASCADE, subject → RESTRICT, `cancelled_by` → SET NULL.
- `end_time` is computed and stored at insert time. Changing a service's duration doesn't move existing appointments.

## Conventions

Module and function docstrings explain *why*, often under capitalised headings (`WHY THESE ARE BUILT BY A FACTORY`), and they matter for understanding the code. Keep them when refactoring and match their style. Changing a Settings default changes behaviour for every host that doesn't pass one, so treat it as a breaking change.

## Tasks and docs

Tasks live on the `KALENS` board in `../board`, never in this repo or in GitHub issues (turned off). How tickets and test IDs work is the workspace's `../docs/WORKFLOW.md`; docs follow `../docs/STYLE.md`.

## Git identity

The project author is `Maya Morales <aka.mayberries@proton.me>` (see `pyproject.toml`). Per the parent `../CLAUDE.md`, set git identity with `--local` only and never `--global`, because the global config is a different, work identity. This repo already has it set locally.
