"""Keep the full root suite off maintainers' machines.

The whole suite runs in CI (`.github/workflows/test.yml`) on every pull request; locally, name the
test files or tests you need. A directory argument, or a bare `pytest` (which falls back to
`testpaths = tests`), means the whole suite, so this guard stops it before collection unless it runs
on GitHub Actions or the escape variable is set. Naming every test module counts as the whole suite too.
The guard catches accidents, not a deliberate opt-out: `--noconftest` skips it like the escape does.
See AGENTS.md (Commands) and the runbook.
"""

import os
from pathlib import Path

import pytest

ESCAPE = "WORKCHARTER_ALLOW_FULL_SUITE"


def _whole_suite_args(config: pytest.Config) -> list[str]:
    """Directory arguments, or file arguments that together name every test module."""
    base = Path(config.invocation_params.dir)
    found, files = [], set()
    for arg in config.args:
        path = (base / arg.split("::", 1)[0]).resolve()
        if path.is_dir():
            found.append(arg)
        elif "::" not in arg:
            files.add(path)
    every_module = set(Path(__file__).resolve().parent.glob("test_*.py"))
    if every_module and every_module <= files:
        found.append("every tests/test_*.py module")
    return found


def pytest_configure(config: pytest.Config) -> None:
    if os.environ.get("GITHUB_ACTIONS") == "true" or os.environ.get(ESCAPE) == "1":
        return
    if hasattr(config, "workerinput"):
        return  # an xdist worker: its controller already decided
    whole = _whole_suite_args(config)
    if whole:
        pytest.exit(
            f"refusing to run the whole suite locally ({', '.join(whole)}): the full suite runs in CI. "
            "Name test files or tests instead (e.g. tests/test_repo_governance.py or "
            "tests/test_template.py::<name>), push to the draft PR and read the result with "
            f".github/scripts/ci_result.sh. Set {ESCAPE}=1 only when the owner asks for a local full run.",
            returncode=pytest.ExitCode.USAGE_ERROR,
        )
