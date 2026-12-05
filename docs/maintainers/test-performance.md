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

## Sharding results

CI run `47473395408` on base `0a50a42` is the pre-sharding comparison; run `47482090962` on
`6396c5a` is the sharded result. Both used Ubuntu 26.04 runners, eight xdist workers and the same
test workflow. Each sharded matrix leg passed **545 tests with 2 skips**. These are single-run
wall-clock comparisons, so treat small changes as directional rather than controlled benchmarks.

| Python / Copier | Before: full suite | After: full suite | Change |
|---|---:|---:|---:|
| 3.13 / latest | 256.68 s | 136.19 s | -47% |
| 3.13 / floor (9.6) | 342.26 s | 179.02 s | -48% |
| 3.14 / latest | 245.74 s | 234.56 s | -5% |
| 3.15 / latest | 379.18 s | 233.45 s | -38% |

On Python 3.13 with latest Copier, the former canonical tool-suite item took 173.87 s; the
eight new shard items took 13.55–45.86 s each (the catch-all was longest). On the floor leg,
they took 18.32–56.64 s each. The Python 3.14 full-suite improvement was modest, so recheck that
leg on later runs rather than assuming the same gain as the other matrix legs.

## What runs

- Each xdist worker shares read-only full/agent, full/owner and default generated projects where
  answers match. Tests that mutate generated projects first copy them to a private `tmp_path`.
- The tool-suite test copies a full/owner project, seeds a work item, a question and a 1 MB file,
  then installs the root `tool-tests/` files into `tools/tests/`. Eight pytest items execute the
  suite: four stable SHA-256 buckets for `EvalHarnessTests`, dedicated lifecycle, adapter and health
  class shards, and a catch-all for every other class. A discovery-only item uses the same runner
  and verifies every discovered unittest ID belongs to exactly one nonempty shard.
- The lean, full-discovery and cut-evals tests use `unittest.TestLoader` to check test discovery.
  Discovery catches missing cases or import errors; the eight shard items execute the cases against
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

To run the tool suite by hand in a full or lean generated project, use the
[tool test procedure](../../tool-tests/README.md). Lean execution is useful when investigating
optional-module skip behavior because the root suite checks discovery for that profile.
