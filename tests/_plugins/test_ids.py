"""
The `test_id` marker: ties a test to the test case(s) it proves, by the IDs in
its story (the workspace's `docs/WORKFLOW.md`).

    @pytest.mark.test_id("PLT-002")
    def test_a_malformed_id_stops_the_run(...): ...

    pytestmark = pytest.mark.test_id("PLT-003")   # every test in the module

- The marker is registered in pyproject.toml, with `--strict-markers`.
- IDs are checked at collection: anything that isn't `XXX-NNN` stops the run.
- `pytest --test-id PLT-002` (repeatable) runs only the tests with that ID,
  and stops the run if no collected test carries one of the IDs asked for.
- Each ID is added to the test's `user_properties`, so it shows up in JUnit
  reports (`--junitxml`).

Marking is optional: an unmarked test runs as usual.

WHY AN ID NO TEST CARRIES IS AN ERROR
A task closes on `./verify.sh <its IDs>`. If an ID matched nothing, pytest
would deselect everything and report success, and the task would close with
no test behind it. verify.sh relies on this check (via `--collect-only`)
instead of searching the source, which also finds IDs in comments and in
compiled bytecode.
"""

import re

import pytest

MARKER = "test_id"
TEST_ID_PATTERN = re.compile(r"^[A-Z]{3}-\d{3}$")


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--test-id",
        action="append",
        default=[],
        metavar="XXX-NNN",
        help="Only run tests marked with this test ID (repeatable).",
    )


def _test_ids(item: pytest.Item) -> set[str]:
    ids: set[str] = set()
    for marker in item.iter_markers(name=MARKER):
        if not marker.args:
            raise pytest.UsageError(f"{item.nodeid}: @pytest.mark.{MARKER}() needs at least one ID")
        for test_id in marker.args:
            if not isinstance(test_id, str) or not TEST_ID_PATTERN.match(test_id):
                raise pytest.UsageError(
                    f"{item.nodeid}: {test_id!r} isn't a test ID (expected XXX-NNN, e.g. PLT-002)"
                )
            ids.add(test_id)
    return ids


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    wanted = set(config.getoption("test_id") or [])
    selected: list[pytest.Item] = []
    deselected: list[pytest.Item] = []
    found: set[str] = set()

    for item in items:
        ids = _test_ids(item)
        found |= ids
        for test_id in sorted(ids):
            item.user_properties.append((MARKER, test_id))
        (selected if not wanted or ids & wanted else deselected).append(item)

    missing = sorted(wanted - found)
    if missing:
        raise pytest.UsageError(f"no test carries {', '.join(missing)}")

    if deselected:
        config.hook.pytest_deselected(items=deselected)
        items[:] = selected
