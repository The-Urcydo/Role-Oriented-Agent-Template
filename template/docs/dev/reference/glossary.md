---
title: Glossary
type: reference
status: active
summary: Terms for the template, generated projects, documentation, the agent harness and the work tracker.
---
# Glossary

| Term | Meaning |
|---|---|
| Adapter | Tool-specific material derived from the tool-neutral harness, such as `.claude/agents/builder.md`. |
| Advisor | The role that shapes a shared understanding with the human owner, writes the confirmed brief and owns decisions and the harness. |
| Architecture decision record (ADR) | A numbered Markdown decision with its context, options, outcome and consequences, in the owning repository's `docs/decisions/`. |
| Audience | The intended reader of a document. The folder sets the default and the checked `audience` field can override it in the index. |
| Canceled | Terminal status for a dropped work item. |
| Charter | A role's `ROLE.md`, which defines its routing, access, limits, responsibilities and checked skill list. |
| Core | The required files and behavior that remain usable when every optional module is cut. |
| Diátaxis | Four documentation purposes that guide where a page belongs: tutorial, how-to, reference and explanation. |
| Evidence | A command and result, an inspected artifact or a cited source supporting a specific claim. |
| Generated file | A derived file such as an index, board, roster or adapter. Rebuild it from its source. |
| Generated project | A project Copier created from the template, with its own code, work and decisions. |
| Golden task | A versioned harness scenario with seeded inputs and a grader. A fixture run checks the scenario's setup and grading. |
| Grant | The human owner's own words authorizing an action within an exact scope, with the source and date recorded. |
| Harness | Tool-neutral roles, protocols, skills and indexes under `agents/`. |
| Human owner | The person who makes reserved decisions, accepts reserved risks and approves on the forge. |
| Human queue | `work/HUMAN.md`, generated from questions pending the human owner's decision. |
| Independent review | Verification by a session separate from the build, following the review protocol's independence and fresh-session rules. |
| Layout | The selection of initial code directories, such as `single` or `workspace`. |
| Light item | A work item kept in a single Markdown file. |
| Machine record | The keys `transition.py` writes into a work item's front matter: status, owner, next action, evidence, `built_by`, `reviewed_by` and `review_tier`. |
| Memory | The `memory/` folder: one durable fact per file, indexed by `MEMORY.md`, readable by any agent. |
| Merge policy | The project's rule for who merges: `agent` (an agent merges after CI and an independent `agent-review` on the exact head) or `owner` (the owner grants each merge). It is the Copier answer `merge_policy`; `AGENTS.md` rule 8 names it. |
| Module | An optional, self-contained part of this project that can be cut. |
| Orchestrator | The role that turns requests and briefs into briefed items, dispatches and clears work, keeps docs and the changelog true, and merges as the merge policy allows. |
| Owner role | The role responsible for a folder or for advancing a work item, recorded in `owner_role`. |
| Placeholder | A deliberately unfinished file or area marked for this project to fill or remove. |
| Portable skill | A skill that works with only its own folder installed. |
| Profile | A preset selection of modules, with `custom` for project-specific choices. |
| Protocol | Rules shared across roles for how work moves and when the human owner decides. |
| Review tier | How much independent review a change needs (0, 1 or 2), computed from its diff by `tools/review_tier.py`. |
| Role | A named job an agent can perform, declared in `agents/roles/<role>/ROLE.md`. The four roles are advisor, orchestrator, builder and reviewer. |
| Skill | A reusable method under `agents/skills/<name>/SKILL.md`, listed by a charter and loaded under the agent tool's discovery or preload rules. |
| Stale | An active work item not updated for 14 days. Computed, never a status: the checker prints a note that never fails. |
| Template | The upstream Copier product. Its source repository supplies the `template/` payload. |
| Tracker-bound skill | A skill using the project tracker's commands or artifacts and declaring `requires: work-tracker` in `metadata`. |
| Work item | A tracked unit of work with a status, an owner role and a record in the front matter of its brief. |
| Work tracker | The conventions and tools that manage work items, transitions, evidence and questions under `work/`. |
