# workcharter

A [Copier](https://copier.readthedocs.io) template for one human and several AI agents working in one repository.

[![CI](https://github.com/nguyenquocduyloc/workcharter/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/nguyenquocduyloc/workcharter/actions/workflows/test.yml)
[![Release](https://img.shields.io/github/v/release/nguyenquocduyloc/workcharter?sort=semver&label=release)](https://github.com/nguyenquocduyloc/workcharter/releases)
[![License: MIT](https://img.shields.io/github/license/nguyenquocduyloc/workcharter)](LICENSE)
[![Python 3.13+](https://img.shields.io/badge/python-3.13%2B-blue)](#quick-start)
[![Copier](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/copier-org/copier/master/img/badge/badge-grayscale-inverted-border-orange.json)](https://github.com/copier-org/copier)

## Quick start

**Requires** Python 3.13+, Git and Copier 9.6+.

The command below uses the latest release tag. To pin a release, add `--vcs-ref <tag>`; the tags are on the [releases page](https://github.com/nguyenquocduyloc/workcharter/releases). To try an unreleased branch, see the [maintainer runbook](docs/maintainers/runbook.md).

From an active Python 3.13+ virtual environment, run:

```bash
python -m pip install 'copier>=9.6.0'
python -m copier copy --trust gh:nguyenquocduyloc/workcharter projects/my-app/my-app
cd projects/my-app/my-app
git init && git add -A && git commit -m "Initial commit from workcharter"
python -B tools/check.py --strict
python -B tools/check.py --stubs
```

Copier asks a few questions: the project name and description, the profile, layout, Claude adapter, merge policy and license. `--trust` lets Copier run the trusted template's tasks to build the indexes and agent adapters. Use the same environment's Python for Copier and the project tools. The initial commit gives Copier a pristine baseline. `--stubs` lists placeholders to fill or remove. Follow the [bootstrap guide](template/docs/dev/how-to/bootstrap-from-template.md) in your generated project.

## What you get

| Layer | Folder | Purpose |
|---|---|---|
| Documentation | `docs/` | Docs by audience and Diátaxis type, plus project decision records numbered from `0000` |
| Work tracker | `work/` | Work items with a six-state lifecycle and a machine-written record (who built, who reviewed, at which tier, with what evidence), a generated board and a human queue |
| Repo memory | `memory/` | Durable facts that outlive a session or an item, one per file with a generated index; vendor-neutral |
| Agent harness | `agents/` | Shared protocols, four role charters (advisor, orchestrator, builder, reviewer) and one flat skill library |
| Tooling | `tools/` | Standard-library Python (3.13+) for health checks, sync, work tracking and other project tasks |
| Code | Layout-dependent | Placeholder directories for your own stack |

Copier generates projects from `template/`. This repository maintains that source, the tests and the upstream decision records. See the [design rationale](docs/design/design-rationale.md).

## Profiles and layouts

| Profile | Optional modules |
|---|---|
| `full` | product, operations, security, release, infra, evals, github |
| `standard` (default) | product, operations, github |
| `lean` | None |
| `custom` | Choose the modules |

| Layout | Code directories |
|---|---|
| `single` (default) | `src/`, `tests/` |
| `workspace` | `apps/`, `packages/`, `tests/` |
| `data-ml` | `src/`, `data/`, `notebooks/`, `tests/` |
| `minimal` | None |

The [module cut guide](template/docs/dev/how-to/cut-a-module.md) shows how to remove a module and record the cut in `.copier-answers.yml` so later updates preserve it.

## Merge policy

The question `merge_policy` decides who merges. With `owner` (the default), the owner grants each merge. To opt in to `agent`, where the orchestrator merges after CI and an independent agent review are green on the exact head, pass `--data merge_policy=agent` at `copier copy`, or update an existing project with `python -m copier update --trust --data merge_policy=agent`. Read the [merge policy page](template/docs/dev/explanation/merge-policy.md) before opting in.

## Supported tools

- **Claude Code** uses generated `.claude/` adapters and `CLAUDE.md` shims, enabled by default.
- **OpenCode** follows `AGENTS.md` and its pointers into the Markdown harness. The skill installer can copy portable skills to `.opencode/skills/`.
- **Codex** discovers `AGENTS.md` and can load project skills from `.agents/skills/`. See [Use Codex](template/docs/dev/how-to/use-with-other-agents.md#use-codex).
- Install skills for Claude Code, Codex, OpenCode and other tools from the [generated workcharter-skills mirror](https://github.com/nguyenquocduyloc/workcharter-skills); see [ADR 0027](docs/decisions/0027-publish-the-skills-through-a-generated-mirror-repository.md).

Other tools can compile `AGENTS.md` into native configuration with a dedicated compiler such as rulesync or ruler. Golden task fixtures verify the scenario setup and grading against reference outcomes. Live agent evaluations run separately with an agent CLI.

## Update a released project

Read the [release notes](https://github.com/nguyenquocduyloc/workcharter/releases) first. A breaking release says so at the top and lists the affected paths and the exact manual steps; a Copier migration is not promised ([ADR 0019](docs/decisions/0019-retire-the-migration-promise-and-add-a-merge-policy.md)). Then start with a clean Git project and run `python -m copier update --trust` from its root: Copier asks the questions added since your version once, and recorded module cuts stay cut. Review the merged changes, resolve conflicts, do the manual steps, resync and run the project checks. See the [update guide](template/docs/dev/how-to/update-from-template.md).

## Built with

This project was built by one human working with AI models and agent harnesses as collaborators, not tools. [ACKNOWLEDGEMENTS.md](ACKNOWLEDGEMENTS.md) names each of them and the part they played.

## Maintain or contribute

[AGENTS.md](AGENTS.md) holds the standing rules. The [maintainer runbook](docs/maintainers/runbook.md) covers branch testing and releases. Read [CONTRIBUTING.md](CONTRIBUTING.md), the [Code of Conduct](CODE_OF_CONDUCT.md), the [security policy](SECURITY.md) for private vulnerability reports and the [MIT License](LICENSE).

## Releasing

Follow the [maintainer release procedure](docs/maintainers/runbook.md#release).
