---
title: Naming conventions
type: reference
status: active
summary: Names for documents, work items, roles, skills, branches, commands and metadata in a generated project.
---
# Naming conventions

When referring to the upstream Copier source, use “the template.” Use “this project” for the repository it generated. Use Claude Code, OpenCode and Codex for agent tools, and Claude and DeepSeek for models.

| Thing | Convention | Example |
|---|---|---|
| Ordinary files and folders | Lowercase kebab-case for docs, grouped by audience and type. Preserve controlled names and language-specific conventions. | `docs/dev/how-to/cut-a-module.md` |
| Reserved filenames | Keep the exact spelling of `README.md`, `AGENTS.md`, `CLAUDE.md`, `ROLE.md`, `SKILL.md`, generated `INDEX.md`, `ROSTER.md`, `ACTIVE.md`, `MEMORY.md`, `HUMAN.md` and forge filenames. The template's Jinja source files use `.jinja`. | `docs/INDEX.md`, `.github/CODEOWNERS` |
| Work item ID and branch | Use `YYYY-MM-DD-kebab-slug` for the ID and folder, append `.md` for a light item and prefix `item/` for the branch. | `work/items/2026-11-01-add-login/`, `work/items/2026-11-01-fix-typo.md`, `item/2026-11-01-add-login` |
| Human question ID | Use `Q-NNNN` with four digits. | `Q-0012` |
| Decision records | Number files `NNNN-kebab-title.md` from `0000` in this project's `docs/decisions/`. Put the number and sentence-case title in the H1. Link from “ADR NNNN” to the exact file. | `0007-use-postgresql.md`, `# 0007: Use PostgreSQL` |
| Roles | Use a lowercase role name matching the folder and the charter's `role` field. | `agents/roles/reviewer/ROLE.md`, `role: reviewer` |
| Skills | Use 1–64 lowercase ASCII letters or digits separated by single hyphens. The folder and `name` must match. List the skill by name in the charter's `skills` field. | `agents/skills/review-work/SKILL.md`, `skills: [review-work]`. The security skill is `agents/skills/review-security/SKILL.md`. |
| Commands | Spell filenames and flags as the tools accept them. Python scripts use snake_case. | `python3 tools/new_skill.py`, `python3 tools/check.py --strict` |
| Human titles and commit messages | Use sentence case. Use the imperative for how-tos and commits. Put the item ID in the commit message for tracked work. | `Add login form (2026-11-01-add-login)` |
| Dates | Use ISO 8601 calendar dates in fields such as `created` and `updated`. | `2026-11-01` |

Keep controlled folders such as `_templates` spelled exactly. The docs checker and index ignore docs folders starting with `_`. Regenerate derived files from their inputs. For keys and accepted values such as `owner_role`, `skills` and `metadata.requires`, use the [front matter schema](front-matter.md).
