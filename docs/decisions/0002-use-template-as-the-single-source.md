---
title: Use template/ as the single source
type: decision
status: accepted
summary: Keep generated project content and the skill library in template/ and keep maintainer material at the root.
date: 2026-11-21
decision_makers: human
supersedes: []
replaces: ["Repo-Template 0004"]
---
# 0002: Use template/ as the single source

## Context and problem statement

A generated project needs a complete day-one skeleton. The template repository also needs its own
tests, tooling, CI, governance and design history. Keeping copies in both places would let the
shipped version drift.

## Decision outcome

`template/` owns all generated content and the canonical role and skill library. Root-level tooling,
tests, CI, governance and maintainer docs serve this repository. [Copier configuration](../../copier.yml)
selects the template subtree, profiles and layouts. Its full, standard, lean and custom profiles
and single, workspace, data-ml and minimal layouts use the same source.

The full profile is the default. Optional parts have declared paths and remain cuttable after
generation. Core stays independent of optional paths, so deleting an optional module and rebuilding
the indexes leaves the remaining project valid. A recorded cut persists across updates.

### Confirmation

[Template integration tests](../../tests/test_template.py) exercise generation, cuts and updates.
See the [module manifest](../../template/tools/modules.json) and the
[project module removal procedure](../../template/docs/dev/how-to/cut-a-module.md).
