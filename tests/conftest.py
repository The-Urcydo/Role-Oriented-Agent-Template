"""Keep the full root suite off maintainers' machines.

The whole suite runs in CI (`.github/workflows/test.yml`) on every pull request; locally, name the
test files or tests you need. A directory argument, or a bare `pytest` (which falls back to
`testpaths = tests`), means the whole suite, so this guard stops it before collection unless it runs
on GitHub Actions or the escape variable is set. See AGENTS.md (Commands) and the runbook.
"""

import os
from pathlib import Path

import pytest

ESCAPE = "ROAT_ALLOW_FULL_SUITE"


def _directory_args(config: pytest.Config) -> list[str]:
    base = Path(config.invocation_params.dir)
    found = []
    for arg in config.args:
        path = arg.split("::", 1)[0]
        if (base / path).is_dir():
            found.append(arg)
    return found


def pytest_configure(config: pytest.Config) -> None:
    if os.environ.get("GITHUB_ACTIONS") == "true" or os.environ.get(ESCAPE) == "1":
        return
    if hasattr(config, "workerinput"):
        return  # an xdist worker: its controller already decided
    directories = _directory_args(config)
    if directories:
        pytest.exit(
            f"refusing to run a whole directory locally ({', '.join(directories)}): the full suite runs in CI. "
            "Name test files or tests instead (e.g. tests/test_repo_governance.py or "
            "tests/test_template.py::<name>), push to the draft PR and read the result with "
            f".github/scripts/ci_result.sh. Set {ESCAPE}=1 only when the owner asks for a local full run.",
            returncode=pytest.ExitCode.USAGE_ERROR,
        )
