"""The full root suite runs in CI, not on a maintainer's machine (tests/conftest.py)."""

import configparser
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parent.parent
REFUSAL = "the full suite runs in CI"


def _local_env(**extra: str) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items()
           if k not in ("GITHUB_ACTIONS", "WORKCHARTER_ALLOW_FULL_SUITE") and not k.startswith("PYTEST_")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.update(extra)
    return env


def _collect(*args: str, cwd: Path = REPO, **extra: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-B", "-m", "pytest", *args, "--collect-only", "-q", "-p", "no:cacheprovider"],
                          cwd=cwd, env=_local_env(**extra), capture_output=True, text=True, timeout=120)


@pytest.mark.parametrize("args, cwd", [((), REPO), (("tests",), REPO), (("tests/",), REPO), ((".",), REPO),
                                       (("tests", "-k", "governance"), REPO), ((), REPO / "tests")])
def test_a_whole_directory_run_is_refused_locally(args, cwd):
    r = _collect(*args, cwd=cwd)
    assert r.returncode == pytest.ExitCode.USAGE_ERROR, r.stdout + r.stderr
    assert REFUSAL in r.stdout + r.stderr


def test_naming_every_test_module_is_refused_locally():
    modules = sorted(str(m.relative_to(REPO)) for m in (REPO / "tests").glob("test_*.py"))
    r = _collect(*modules)
    assert r.returncode == pytest.ExitCode.USAGE_ERROR, r.stdout + r.stderr
    assert REFUSAL in r.stdout + r.stderr


def test_named_test_files_run_locally():
    r = _collect("tests/test_repo_governance.py", "tests/test_supported_versions.py")
    assert r.returncode == 0, r.stdout + r.stderr
    assert REFUSAL not in r.stdout + r.stderr


@pytest.mark.parametrize("extra", [{"GITHUB_ACTIONS": "true"}, {"WORKCHARTER_ALLOW_FULL_SUITE": "1"}])
def test_ci_and_the_escape_variable_allow_the_whole_suite(extra):
    r = _collect("tests", **extra)
    assert r.returncode == 0, r.stdout + r.stderr


def test_a_local_run_is_serial_by_default_and_ci_runs_in_parallel():
    ini = configparser.ConfigParser()
    ini.read(REPO / "pytest.ini", encoding="utf-8")
    addopts = ini.get("pytest", "addopts", fallback="")
    assert "-n" not in addopts.split() and "--numprocesses" not in addopts, \
        "xdist flags belong in test.yml, so a local run stays on one core"
    steps = yaml.safe_load((REPO / ".github/workflows/test.yml").read_text(encoding="utf-8"))["jobs"]["template"]["steps"]
    runs = [s["run"] for s in steps if "pytest tests" in s.get("run", "")]
    assert len(runs) == 1 and "-n auto" in runs[0], runs
