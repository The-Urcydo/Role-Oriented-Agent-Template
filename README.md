# Role-Oriented-Agent-Template

A [Copier](https://copier.readthedocs.io) template for one human and several AI agents working in one repository.

[![CI](https://github.com/The-Urcydo/Role-Oriented-Agent-Template/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/The-Urcydo/Role-Oriented-Agent-Template/actions/workflows/test.yml)
[![Release](https://img.shields.io/github/v/release/The-Urcydo/Role-Oriented-Agent-Template?sort=semver&label=release)](https://github.com/The-Urcydo/Role-Oriented-Agent-Template/releases)
[![License: MIT](https://img.shields.io/github/license/The-Urcydo/Role-Oriented-Agent-Template)](LICENSE)
[![Python 3.13+](https://img.shields.io/badge/python-3.13%2B-blue)](#quick-start)
[![Copier](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/copier-org/copier/master/img/badge/badge-grayscale-inverted-border-orange.json)](https://github.com/copier-org/copier)

## Quick start

**Requires** Python 3.13+, Git and Copier 9.6+.

The first release is `v0.1.0`. The owner authorizes it after the required checks pass and the golden eval evidence is accounted for. Until then, use the following command in a disposable directory to preview the committed `HEAD`. Start projects you plan to keep from a release tag. Once the release exists, omit `--vcs-ref HEAD` to use the latest release, or pass `--vcs-ref v0.1.0` to select the first.

From an active Python 3.13+ virtual environment, run:

```bash
python -m pip install 'copier>=9.6.0'
python -m copier copy --trust --vcs-ref HEAD gh:The-Urcydo/Role-Oriented-Agent-Template projects/my-app/my-app
cd projects/my-app/my-app
git init && git add -A && git commit -m "Initial commit from Role-Oriented-Agent-Template"
python -B tools/check.py --strict
python -B tools/check.py --stubs
```

`--trust` lets Copier run the trusted template's tasks to build the indexes and agent adapters. Use the same environment's Python for Copier and the project tools. The initial commit gives Copier a pristine baseline. `--stubs` lists placeholders to fill or remove. Follow the [bootstrap guide](template/docs/dev/how-to/bootstrap-from-template.md) in your generated project.

## What you get

| Layer | Folder | Purpose |
|---|---|---|
| Documentation | `docs/` | Docs by audience and Diátaxis type, plus project decision records numbered from `0000` |
| Work tracker | `work/` | Work items, handoffs, a generated board and human queue, with evidence and independent review required to mark work done |
| Agent harness | `agents/` | Shared protocols, eight role charters in the full profile and one flat skill library |
| Tooling | `tools/` | Standard-library Python (3.13+) for health checks, sync, work tracking and other project tasks |
| Code | Layout-dependent | Placeholder directories for your own stack |

Copier generates projects from `template/`. This repository maintains that source, the tests and the upstream decision records. See the [design rationale](docs/design/design-rationale.md).

## Profiles and layouts

| Profile | Optional modules |
|---|---|
| `full` (default) | product, operations, security, release, infra, evals, github |
| `standard` | product, operations, github |
| `lean` | None |
| `custom` | Choose the modules |

| Layout | Code directories |
|---|---|
| `single` (default) | `src/`, `tests/` |
| `workspace` | `apps/`, `packages/`, `tests/` |
| `data-ml` | `src/`, `data/`, `notebooks/`, `tests/` |
| `minimal` | None |

The [module cut guide](template/docs/dev/how-to/cut-a-module.md) shows how to remove a module and record the cut in `.copier-answers.yml` so later updates preserve it.

## Supported tools

- **Claude Code** uses generated `.claude/` adapters and `CLAUDE.md` shims, enabled by default.
- **OpenCode** follows `AGENTS.md` and its pointers into the Markdown harness. The skill installer can copy portable skills to `.opencode/skills/`.
- **Codex** discovers `AGENTS.md` and can load project skills from `.agents/skills/`. See [Use Codex](template/docs/dev/how-to/use-with-other-agents.md#use-codex).

The Cursor, GitHub Copilot and Gemini CLI adapters ship disabled. See the [tool setup guide](template/docs/dev/how-to/use-with-other-agents.md) and [adapter reference](template/agents/adapters/README.md). Golden task fixtures verify the scenario setup and grading against reference outcomes. Live agent evaluations run separately with an agent CLI.

## Update a released project

After `v0.1.0`, read the [release notes](https://github.com/The-Urcydo/Role-Oriented-Agent-Template/releases), start with a clean Git project and run `python -m copier update --trust` from its root. Review the merged changes, resolve conflicts, resync and run the project checks. Recorded module cuts stay cut. Breaking updates of released projects ship a Copier migration and a test that upgrades a real generated project. See the [update guide](template/docs/dev/how-to/update-from-template.md) and [ADR 0012](docs/decisions/0012-start-releases-at-v0-1-0.md).

## Maintain or contribute

[AGENTS.md](AGENTS.md) holds the standing rules. The [maintainer runbook](docs/maintainers/runbook.md) covers branch testing and releases. Read [CONTRIBUTING.md](CONTRIBUTING.md), the [Code of Conduct](CODE_OF_CONDUCT.md), the [security policy](SECURITY.md) for private vulnerability reports and the [MIT License](LICENSE).

## Releasing

Follow the [maintainer release procedure](docs/maintainers/runbook.md#release).
