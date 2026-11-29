---
title: Declare skill dependencies for standalone installation
type: decision
status: accepted
summary: Install portable skills by default from the canonical library and declare the work-tracker dependency for other skills.
date: 2026-11-21
decision_makers: human
supersedes: []
replaces: []
---
# 0009: Declare skill dependencies for standalone installation

## Context and problem statement

The template's procedures are useful outside generated projects. Some depend on project tools
or work state. A second standalone library would need a parallel maintenance and review path.

## Decision outcome

This is the standalone installation boundary in the owner-accepted Understanding of
2026-11-21, clause 2, and follows the single-source policy in
[ADR 0002](0002-use-template-as-the-single-source.md). A working skill either runs on its own
or declares `metadata.requires: work-tracker`. Tracker-bound methods can speak concretely about
work items and project tools. A portable skill must work from its installed folder without the
tracker.

The [standalone installer](../../template/tools/install_skills.py) is a by-product of the template
and copies the same canonical skill folders, including their supporting files. Bulk installation
defaults to portable skills. An explicit skill name or the tracker-bound bulk opt-in can install
a dependent skill, whose standalone operation is outside the support promise.

### Confirmation

[Project checks](../../template/tools/check.py) inspect portable references. The
[installer tests](../../tests/test_template.py) cover selection, content and targets.
