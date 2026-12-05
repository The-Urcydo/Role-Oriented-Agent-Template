# Tool tests (template repo only)

These two files are the unit tests for the tools in `template/tools/`. They live here, at the
repository root, so **generated projects do not ship them**. `tests/test_template.py` copies them
into a seeded generated project as `tools/tests/` and runs them through twenty pytest shard items:
ten stable SHA-256 buckets for `EvalHarnessTests`, split `WorkLifecycleTests` and `AdapterTests`
items, dedicated `HealthTests`, `ModuleTests`/`WorktreeTests`, skills, review-tier and front-matter
class items, plus a catch-all for every other class. The project is shared read-only within each
xdist worker; unittest cases use their own disposable project copies.

`test_tool_test_shards_cover_every_discovered_case_once` uses the same runner and discovery logic
without executing cases. It checks that discovery is nonempty, every shard has cases, and every
discovered unittest ID appears exactly once. When adding a test, no shard-table edit is needed
unless it belongs to a class that deserves its own dedicated shard.

`test_merge_guarded.py` tests `tools/merge_guarded.py`, which ships only with the `github` module.
`tests/test_generated_merge_guard.py` copies it into a generated full project and runs it there; in a
project without the guard it skips itself.

To run them by hand, generate a project and copy the files into it:

```bash
copier copy --defaults --trust --vcs-ref HEAD --data project_name=Probe . /tmp/probe
mkdir -p /tmp/probe/tools/tests
cp tool-tests/*.py /tmp/probe/tools/tests/
(cd /tmp/probe && python3 -m unittest discover -s tools/tests -q)
```

The eval-harness file is copied only for profiles with the `evals` module; for a lean project copy
just `test_tools.py`. To run one root-suite shard locally, name its pytest item, for example:

```bash
python -m pytest 'tests/test_template.py::test_tool_tests_pass_in_a_project_with_its_own_data[eval-harness-0]' -q
```

The root suite runs all twenty shard items; see `docs/maintainers/test-performance.md` for the
measured CI timings and baseline.
