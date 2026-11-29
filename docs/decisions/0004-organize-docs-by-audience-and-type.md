---
title: Organize docs by audience and type
type: decision
status: accepted
summary: Group docs by audience and Diátaxis type and give each generated project its own decision sequence.
date: 2026-11-21
decision_makers: human
supersedes: []
replaces: ["Repo-Template 0006", "Repo-Template 0010"]
---
# 0004: Organize docs by audience and type

## Context and problem statement

An agent needs a predictable route to either a procedure, a reference, a tutorial or an
explanation. A generated project owns its own decisions. Shipping numbered template decisions
puts two owners in the same namespace and creates number collisions on update.

## Decision outcome

Group docs by audience first (`dev/` and `user/`) and by Diátaxis type within each audience:
tutorial, how-to, reference and explanation. Keep shared project decisions in `docs/decisions/`.
Each optional doc module is associated with one audience and uses the same types. The index
provides entry points while core docs remain safe to use after any supported module cut.

The root decision sequence is maintainer-only. Under `template/`, ship the
[decision-directory README](../../template/docs/decisions/README.md) and the
[ADR scaffold](../../template/docs/_templates/adr.md). The
[project numbering tool](../../template/tools/new_adr.py) creates that project's first ADR as
0000. A new generated project's decision directory starts with only its README.

### Confirmation

[Template reference tests](../../tests/test_template.py) check the shipped scaffold, project-local
citations and absence of numbered root records. See the [Copier boundary in ADR 0002](0002-use-template-as-the-single-source.md).
