---
title: Update from the template
type: how-to
status: active
summary: Update a released Copier project, resolve conflicts, and verify that deliberate module cuts stay in place.
related_code: [tools/template_status.py, tools/remove_module.py, tools/sync_indexes.py, tools/sync_agents.py, tools/check.py]
---
# Update from the template

Use this procedure for a Git project generated from a released version, with `.copier-answers.yml` present. Run Copier and the project tools with Python 3.13 or newer. Install Copier into that interpreter's environment and check `python3 -V` and `python3 -m copier --version` before updating.

To pin a release or preview an unreleased ref, see [how to choose a template ref](bootstrap-from-template.md#choose-a-template-ref).

## Steps

1. Optionally run `python3 tools/template_status.py` to look for a newer release. With the `github` module installed, the weekly `.github/workflows/template-update.yml` notifier runs the check and keeps at most one open update issue. The maintainer runs the update.
2. Read the release notes for the versions you will cross. A breaking release is labelled `breaking`, and its notes list the affected paths and the exact manual steps. Copier does not promise a migration for it: the update brings the new template files, and you do the manual steps by hand. Some releases carry a migration when one is cheap and safe.
3. Commit or stash local changes and check that `git status` is clean.
4. Run `python3 -m copier update --trust`. Use `--vcs-ref <tag>` to choose a specific release. Copier compares the old and new template versions with your project changes. Pass `--trust` for a trusted template so Copier can run the sync tasks and any migration a release ships. Copier asks the questions added since your version once (for example `merge_policy`); `--defaults` takes their defaults. To keep owner-granted merges explicit, update with `--data merge_policy=owner`; to opt into agent merges later, use `--data merge_policy=agent`.
5. Resolve conflict markers in source files. If you chose `--conflict rej` at the update step, review the `.rej` files and apply the relevant changes. `check.py` reports remaining conflict markers. Recover project edits from Git if a move or replacement obscures them.
6. Regenerate after Copier and any conflict resolution, then verify.

   ```bash
   python3 tools/sync_indexes.py &&
   python3 tools/sync_agents.py &&
   python3 tools/check.py --strict
   ```

7. Review the diff, including renamed files, and commit. Run the project's tests for any behavior affected by the update.

## If something goes wrong

- Before regenerating conflicted output, check the source and save any local edits you want to keep in the source or a backup. Adapter sync can replace files listed in its manifest. If it reports a divergent file it does not own, inspect it, then move it aside or remove it before running sync again.
- If a module you cut came back, check that `.copier-answers.yml` has `profile: custom` and lists the modules you kept. Use the [module cut procedure](cut-a-module.md) to record the cut and regenerate, then rerun the checks above.
