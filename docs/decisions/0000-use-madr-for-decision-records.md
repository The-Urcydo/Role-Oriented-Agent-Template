---
title: Use MADR for decision records
type: decision
status: accepted
summary: Record significant decisions as numbered Markdown ADRs in docs/decisions using the MADR template.
date: 2026-11-01
decision_makers: human
supersedes: []
replaces: ["Repo-Template 0000"]
---
# 0000: Use MADR for decision records

## Context and problem statement

Many agents and one human make decisions that outlive any session. Without a durable record, agents re-litigate settled choices or undo them unknowingly. What format should decision records follow?

## Decision drivers

- Plain Markdown, version-controlled, readable by any agent
- Short decisions stay short; weighty ones can carry trade-off analysis
- Sortable, discoverable file names; tooling for numbering

## Considered options

- MADR (Markdown Architectural Decision Records)
- Nygard's original ADR template
- No formal records (decisions live in chat and commit messages)

## Decision outcome

Use Markdown Architectural Decision Records (MADR) for significant decisions that outlive a session.
Use `NNNN-kebab-title.md` in this directory. Keep short decisions short and record the trade-offs
when they matter.

The consolidation starts one sequence with an explicit `replaces` list for source provenance.
After the cutover, an accepted outcome is immutable. To change it, write a new numbered record that
links to the accepted one it supersedes. Use `supersedes` for a decision within this sequence and
preserve the original record for audit.

### Confirmation

[Root reference tests](../../tests/test_root_references.py) check record numbers, citations and
the `replaces` format. A generated project's [ADR guide](../../template/docs/dev/how-to/write-an-adr.md)
and [numbering tool](../../template/tools/new_adr.py) operate in the project's own sequence.

## More information

- [MADR](https://adr.github.io/madr/)
- [Root decision index and numbering procedure](README.md)
