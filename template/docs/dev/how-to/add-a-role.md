---
title: Add an agent role
type: how-to
status: active
summary: Decide if a new role is warranted, write its charter and skill list, assign ownership, and verify the generated roster and adapters.
related_code: [tools/_lib.py, tools/check.py, tools/sync_indexes.py, tools/sync_agents.py, tools/modules.json]
---
# Add an agent role

## Before you add a role

A new role needs at least one reason to exist:

- Exclusive ownership of paths or item files that no role owns.
- A different access level from its callers.
- The checker half of a maker and checker pair.
- Work output large enough to need its own context window.

For a missing procedure, [add a skill](add-a-skill.md) to an existing role. Harness changes are reviewed at the tier the diff requires (Tier 2 by default) and merge as the project's merge policy says.

## Steps

1. Create one charter at `agents/roles/<role>/ROLE.md`. Use an existing charter and the [role schema](../reference/front-matter.md#role-charters) as starting points. Set `role` to the folder name and `skills` to a list of existing skill names, or `[]` if the role needs none. Give the role a clear mission, read order, limits, completion criteria and escalation triggers. Keep procedures in skills under `agents/skills/`.
2. Give the role exclusive ownership. Set `owner_role: <role>` in each folder's `README.md` that it owns. The nearest ancestor README wins. Use `item_files` for exclusive work-item artifacts and `writes_files` for exclusive root files or an exclusive folder with no `README.md` of its own. `check.py` flags duplicate claims in either list across roles and unknown folder owners.
3. For a lifecycle role, update the dispatch table in [the harness guide](../../../agents/README.md), `DEFAULT_OWNER` in `tools/_lib.py` as applicable and the [lifecycle protocol](../../../agents/protocols/lifecycle.md). For a callable role, set `use_when` to the condition that makes a caller reach for it.
4. If the role belongs to an optional module, group the role folder, any module-only skills or artifacts and any eval task whose `needs_role` names it in that module's paths in `tools/modules.json`, so a cut removes them together. For a role shipped by the template, mirror the exclusions in the template's Copier configuration. Preview the module cut before applying it to a disposable copy.
5. Regenerate and verify.

   ```bash
   python3 tools/sync_indexes.py &&
   python3 tools/sync_agents.py &&
   python3 tools/check.py --strict
   ```

   Confirm the [roster](../../../agents/ROSTER.md) lists the role, its ownership and its skills. If the `evals` module is installed, add a golden task for the new role and verify its fixture. Include the charter, its routing changes and the check results when handing the change to review.

## Removing a role

To retire a role that belongs to an optional module, use the [module cut procedure](cut-a-module.md) to remove its coupled paths. To retire any other role, remove its charter folder, reassign its folder and item ownership, and update the dispatch table, `DEFAULT_OWNER`, the lifecycle protocol, tests, any evals and affected docs. Check its former skills against the roster. Reassign skills that are still useful and remove ones that no role uses. Run the same sync and strict checks.
