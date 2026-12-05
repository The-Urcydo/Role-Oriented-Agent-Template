# Test performance

## Historical baseline

Measured on 2026-12-02 on commit `a59469ac1f2a7a8e9bec1598c579a30acf46521c`, before the generated-project tool tests were sharded, on arm64 macOS 27.3 with 15 logical CPUs. These wall-clock times are retained as historical context; the CI measurements below are current.

| Check | Result | Wall time |
|---|---|---:|
| Governance, root checks and supported versions, serial | 47 passed | 0.37 s |
| Synthetic tagged Copier update, serial | 1 passed | 15.87 s |
| Full root suite, 8 workers | 309 passed | 177.12 s |

The measured runs had no skips and included both workflow linters.

## Sharding results

CI run `47483405371` on exact head `dd78071` (2026-12-05) measured the sharded workflow on
Ubuntu 26.04 with eight xdist workers. Each matrix leg passed **545 tests with 2 skips**. The
earlier run `47482090962` was on implementation head `6396c5a`, not the documented head, and is
not used here. These are single-run wall-clock comparisons, so treat small changes as directional
rather than controlled benchmarks.

| Python / Copier | Before: full suite | After: full suite | Change |
|---|---:|---:|---:|
| 3.13 / latest | 256.68 s | ~154 s | directional |
| 3.13 / floor (9.6) | 342.26 s | 180.21 s | -47% |
| 3.14 / latest | 245.74 s | 141.29 s | -43% |
| 3.15 / latest | 379.18 s | 171.87 s | -55% |

The slowest item in that run was the unbalanced catch-all at 55.44 s. The same code has measured
141–235 s on Python 3.14 across runs, so compare medians of several runs rather than one runner's
sample. The follow-up shard rebalance gives the eval harness and catch-all smaller partitions.

## What runs

- Each xdist worker shares read-only full/agent, full/owner and default generated projects where
  answers match. Tests that mutate generated projects first copy them to a private `tmp_path`.
- The tool-suite test copies a full/owner project, seeds a work item, a question and a 1 MB file,
  then installs the root `tool-tests/` files into `tools/tests/`. Twenty pytest items execute the
  suite: ten stable SHA-256 buckets for `EvalHarnessTests`, split lifecycle and adapter shards,
  dedicated health, module/worktree, skills, review-tier and front-matter class shards, and a
  catch-all for every other class. A discovery-only item uses the same runner and verifies every
  discovered unittest ID belongs to exactly one nonempty shard.
- The lean, full-discovery and cut-evals tests use `unittest.TestLoader` to check test discovery.
  Discovery catches missing cases or import errors; the twenty shard items execute the cases against
  a seeded project. Profile tests run `check.py --strict` across layouts and profiles, including lean.
- The synthetic update test creates local release tags in a disposable template repository and
  checks that Copier delivers an upstream change, preserves a local edit and keeps a cut module
  absent. Use it to isolate regressions in the update path.
- `pytest.ini` limits collection to `tests/` and sets no xdist flags, so a local run is serial. CI runs
  the suite with `-n auto --maxprocesses 8 --dist worksteal`. `tests/conftest.py` refuses a whole-suite
  run outside GitHub Actions; keep full-suite timing runs in CI and use named tests locally.

## Reproduce

Start with the [maintainer test environment](runbook.md#set-up-and-test), with both workflow
linters on `PATH`. Run from a clean checkout and keep test output outside it. For a timing
comparison, record the commit, dependency versions, platform, worker count and skipped tests.

```bash
export PYTHONDONTWRITEBYTECODE=1
time python -B -m pytest tests/test_repo_governance.py tests/test_root_*.py tests/test_supported_versions.py -q -n0 -p no:cacheprovider
time python -B -m pytest tests/test_template.py::test_copier_update_merges_improvements_and_respects_cuts -q -n0 -p no:cacheprovider
python -B -m pytest 'tests/test_template.py::test_tool_tests_pass_in_a_project_with_its_own_data[eval-harness-0]' -q -n0 -p no:cacheprovider
```

A local full-suite run requires the owner's go-ahead and `WORKCHARTER_ALLOW_FULL_SUITE=1`; normally
use named tests locally and let CI run the full suite.

To run the tool suite by hand in a full or lean generated project, use the
[tool test procedure](../../tool-tests/README.md). Lean execution is useful when investigating
optional-module skip behavior because the root suite checks discovery for that profile.
