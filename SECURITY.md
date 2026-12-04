# Security policy

## Reporting a vulnerability

Please report security problems privately. Do not open a public issue with the details. Use GitHub's private vulnerability reporting on the repository where the affected material lives: open the **Security** tab of this repository and choose **Report a vulnerability** for a problem in the template, its tools, its shipped workflows or a distributed skill. For a problem in a project you generated, use that project's Security tab when it has one.

Please include:

- the affected component, such as a tool under `template/tools/`, a post-generation task in `copier.yml`, a shipped workflow, the standalone skill installer, or a skill's `SKILL.md` or script;
- the smallest reproduction or proof that shows the problem;
- the impact you believe it has;
- any suggested fix or mitigation, if you have one.

We will acknowledge your report as soon as we can and keep you informed while it is looked at. This is a small project, so there is no fixed response time. Access and merge boundaries are in [ADR 0025](docs/decisions/0025-move-the-repository-to-the-owners-personal-account.md), [ADR 0014](docs/decisions/0014-protect-main-and-report-security-privately.md) and [ADR 0017](docs/decisions/0017-agent-review-replaces-owner-approval.md); the owner sets the ruleset, and agents merge only after the review gate passes.

## What is in scope

This repository is a Copier template, so the code that can affect you is the code the template generates and runs:

- the standard-library Python tools under `template/tools/`, which run inside generated projects;
- the post-generation tasks in `copier.yml`. Copier's `--trust` flag lets the template run two of its own scripts (`tools/sync_indexes.py` and `tools/sync_agents.py`) after generating a project. Read them, and read any fork you generate from, before you trust it;
- the workflows and configuration the template puts into generated projects;
- the supported standalone skill installer, which copies portable skills from `template/agents/skills/` and skips skills that declare `metadata.requires: work-tracker`; no portability is promised for tracker-bound skills;
- distributed skill instructions when their behavior introduces a vulnerability, for example by making an agent leak private data, run destructive commands or bypass the review gates.

Out of scope: vulnerabilities in Copier itself (please report those to the Copier project), in an agent tool you use with a generated project, and in a project after you generated it, which is yours to maintain. For a genuine third-party import, keep the source URL, exact revision or tag, author, license, local changes and import date in its import record and retain required notices; the policy is in [ADR 0010](docs/decisions/0010-curate-third-party-skill-imports.md). Report missing or misleading provenance privately rather than opening a public issue.

## Supported versions

Supported release tags receive fixes. Include the tag or commit you generated from (the `_commit` line in your project's `.copier-answers.yml`). A copy generated from an unreleased commit is a probe: report a problem in unreleased work against the current `main` head. Older projects should run `copier update --trust` to move to a supported tag. A breaking release is labelled `breaking`, and its release notes list the affected paths and the exact manual steps; a Copier migration is not promised, as [ADR 0019](docs/decisions/0019-retire-the-migration-promise-and-add-a-merge-policy.md) records.
