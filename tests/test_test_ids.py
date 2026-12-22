"""
The test-ID plugin (tests/_plugins/test_ids.py), `make test ID=…` and
`./verify.sh <IDs>`: a task names the test cases that prove it, and these run
only those.

WHY THE NESTED RUNS ARE GUARDED
Three of these tests run the suite again in a subprocess. If `--test-id` ever
stopped filtering, that nested run would be the whole suite, this test
included, and it would recurse. So each one is skipped inside its own nested
run (an environment flag), and the nested run gets its own database name, so
that it can never drop the outer session's `kalens_test`.
"""
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
# Assembled, not written out: no test may carry it, which is the point of PLT-005.
MISSING_ID = "PLT-" + "999"


def _run(args: list[str], flag: str) -> subprocess.CompletedProcess:
    env = {**os.environ, flag: "1", "KALENS_TEST_DB": "kalens_test_nested"}
    return subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True, timeout=300)


@pytest.mark.test_id("PLT-001")
@pytest.mark.skipif(bool(os.environ.get("KALENS_NESTED_MAKE")), reason="the nested run of this test")
def test_make_test_id_runs_only_that_case() -> None:
    result = _run(["make", "-s", "test", "ID=PLT-002"], "KALENS_NESTED_MAKE")
    output = result.stdout + result.stderr

    assert result.returncode == 0, output
    assert "test_a_malformed_id_stops_the_run[plt-1] PASSED" in output
    assert "3 passed" in output
    assert "deselected" in output
    assert "test_make_test_id_runs_only_that_case" not in output


@pytest.mark.test_id("PLT-002")
@pytest.mark.parametrize("bad_id", ["plt-1", "PLT-2", "PLATFORM-002"])
def test_a_malformed_id_stops_the_run(pytester: pytest.Pytester, bad_id: str) -> None:
    pytester.makepyfile(
        test_marked=f"""
        import pytest

        @pytest.mark.test_id("{bad_id}")
        def test_something():
            pass
        """
    )
    result = pytester.runpytest("-p", "tests._plugins.test_ids", "-p", "no:asyncio")

    assert result.ret == pytest.ExitCode.USAGE_ERROR
    result.stderr.fnmatch_lines([f"*test_marked.py::test_something: '{bad_id}' isn't a test ID*"])


@pytest.mark.test_id("PLT-003")
def test_an_unregistered_marker_fails_the_run(pytester: pytest.Pytester) -> None:
    # Run under kalens' own pytest configuration, so this proves its
    # --strict-markers, not pytest's default (which only warns).
    pytester.makepyfile(
        test_typo="""
        import pytest

        @pytest.mark.test_idd("PLT-001")
        def test_something():
            pass
        """
    )
    result = pytester.runpytest(
        "-c", str(ROOT / "pyproject.toml"), "--rootdir", str(pytester.path), "test_typo.py"
    )

    assert result.ret != pytest.ExitCode.OK
    result.stdout.fnmatch_lines(["*'test_idd' not found in `markers` configuration option*"])


@pytest.mark.test_id("PLT-004")
@pytest.mark.skipif(bool(os.environ.get("KALENS_NESTED_VERIFY")), reason="the nested run of this test")
def test_verify_sh_runs_the_syntax_check_and_only_that_case() -> None:
    result = _run(["./verify.sh", "PLT-001"], "KALENS_NESTED_VERIFY")
    output = result.stdout + result.stderr

    assert result.returncode == 0, output
    assert "syntax ok" in output
    assert "test_make_test_id_runs_only_that_case PASSED" in output
    assert "1 passed" in output
    assert "deselected" in output


@pytest.mark.test_id("PLT-005")
def test_verify_sh_with_an_id_no_test_carries_fails_and_runs_nothing() -> None:
    result = _run(["./verify.sh", MISSING_ID], "KALENS_NESTED_VERIFY")
    output = result.stdout + result.stderr

    assert result.returncode != 0, output
    assert MISSING_ID in result.stderr
    assert "syntax ok" not in output
    assert "passed" not in output
    assert "PASSED" not in output
