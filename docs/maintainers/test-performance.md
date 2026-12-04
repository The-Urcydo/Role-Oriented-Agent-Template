# Test performance

## Current baseline

Measured on 2026-12-02 on commit `a59469ac1f2a7a8e9bec1598c579a30acf46521c`, the change that removed the old-name scan's dead opt-in gate, on arm64 macOS 27.3 with 15 logical CPUs. The environment used Python 3.14.7, Copier 9.19.1, pytest 9.2.0, pytest-xdist 3.8.0, PyYAML 6.0.4, actionlint 1.7.12 and zizmor 1.32.0. These are wall-clock times from one machine.

| Check | Result | Wall time |
|---|---|---:|
| Governance, root checks and supported versions, serial | 47 passed | 0.37 s |
| Synthetic tagged Copier update, serial | 1 passed | 15.87 s |
| Full root suite, 8 workers | 309 passed | 177.12 s |

The measured runs had no skips; the old-name scan ran in each. The full run included both workflow linters.
The canonical generated-project tool test took 152.02 s within the parallel run. The
update test took 22.09 s within that run. Compare these tests first when a full run slows down.

## What runs

- The root suite generates a full project, seeds it with a work item, a question and a 1 MB file,
  installs the root `tool-tests/` suite into `tools/tests/` in that disposable project, and runs
  `python -m unittest discover -s tools/tests` there.
- The lean, full-discovery and cut-evals tests use `unittest.TestLoader` to check test discovery.
  Discovery catches missing cases or import errors. Executing the tool
  suite in the full project exercises the test bodies. The profile tests run
  `check.py --strict` across layouts and profiles, including lean.
- The synthetic update test creates local release tags in a disposable template repository and
  checks that Copier delivers an upstream change, preserves a local edit and keeps a cut module
  absent. Use it to isolate regressions in the update path.
- `pytest.ini` limits collection to `tests/` and sets no xdist flags, so a local run is serial. CI runs
  the suite with `-n auto --maxprocesses 8 --dist worksteal`. `tests/conftest.py` refuses a whole-suite
  run outside GitHub Actions; a timing run of the full suite needs `WORKCHARTER_ALLOW_FULL_SUITE=1` and the owner's
  go-ahead, since it loads every core.

## Reproduce

Start with the [maintainer test environment](runbook.md#set-up-and-test), with both workflow
linters on `PATH`. Run from a clean checkout and keep test output outside it. For a timing
comparison, record the commit, dependency versions, platform, worker count and skipped tests.

```bash
export PYTHONDONTWRITEBYTECODE=1
time python -B -m pytest tests/test_repo_governance.py tests/test_root_*.py tests/test_supported_versions.py -q -n0 -p no:cacheprovider
time python -B -m pytest tests/test_template.py::test_copier_update_merges_improvements_and_respects_cuts -q -n0 -p no:cacheprovider
# Full runs only with the owner's go-ahead (they load the machine):
time WORKCHARTER_ALLOW_FULL_SUITE=1 python -B -m pytest tests -q -n auto --maxprocesses 8 --dist worksteal -p no:cacheprovider --durations=20
WORKCHARTER_ALLOW_FULL_SUITE=1 python -B -m pytest tests -q -p no:cacheprovider  # full serial run
```

To run the tool suite by hand in a full or lean generated project, use the
[tool test procedure](../../tool-tests/README.md). Lean execution is useful when investigating
optional-module skip behavior because the root suite checks discovery for that profile.
