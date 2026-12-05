---
title: Publish the skills through a generated mirror repository
type: decision
status: accepted
summary: Publish workcharter's canonical skills through a generated mirror so users can install the release bundle with common agent tools.
date: 2026-12-05
decision_makers: human
supersedes: []
replaces: []
---
# 0027: Publish the skills through a generated mirror repository

## Context and problem statement

The canonical skills are useful beyond workcharter-generated projects, but installing them into
supported agent tools currently means copying them from a generated project. How can users install
the published skills directly without creating a second source of truth or weakening the
standalone-installation boundary?

## Decision drivers

- Keep the workcharter skill library canonical and maintainable in one place.
- Let users install skills through `npx skills` or the Claude Code plugin marketplace.
- Keep tool-specific metadata generated at the adapter boundary.
- Avoid a cross-repository secret in the workcharter publishing workflow.

## Considered options

- Have `nguyenquocduyloc/workcharter-skills` pull from the newest workcharter release tag and
  generate a mirror update.
- Have workcharter push changes to the mirror using a cross-repository secret.
- Make `workcharter-skills` canonical and copy skills back into workcharter.

## Decision outcome

Choose the generated mirror at
[`nguyenquocduyloc/workcharter-skills`](https://github.com/nguyenquocduyloc/workcharter-skills).
The skills in `template/agents/skills/` remain the single source of truth. The mirror's own
workflow pulls the skills from workcharter's newest release tag, copies the source files without
editing them, adds only generated tool-specific metadata, validates the result, and opens a pull
request in the mirror repository. Its version matches the workcharter tag; the initial mirror
version is `v0.4.0`. Nobody edits skills in the mirror.

The generated bundle contains 11 skills: every skill except `tailor-template`, including the
tracker-bound skills. For skills with `metadata.invocation: user`, generation adds
`disable-model-invocation: true` and a Codex `agents/openai.yaml`; for skills with
`metadata.requires: work-tracker`, it adds a `compatibility` line.

Users can install the bundle with `npx skills add nguyenquocduyloc/workcharter-skills` (add
`--skill '*'` for every skill, or `-g` for a global installation), or in Claude Code with
`/plugin marketplace add nguyenquocduyloc/workcharter-skills` followed by
`/plugin install workcharter@workcharter`. These are alternatives: do not install both into Claude
Code. The standalone `tools/install_skills.py` remains the way to copy skills from inside a
workcharter-generated project.

This record relates to [ADR 0002](0002-use-template-as-the-single-source.md), which keeps the
template's skills canonical; [ADR 0005](0005-keep-the-harness-tool-neutral.md), which keeps
tool-specific behavior at adapter boundaries; and [ADR
0009](0009-declare-skill-dependencies-for-standalone-installation.md), which sets the
standalone-installation boundary. It supersedes none of them.

### Consequences

- Good: users can install the published bundle through common skill-installation tools or Claude
  Code without first generating a workcharter project.
- Good: the mirror follows tagged workcharter releases and needs no cross-repository secret in
  workcharter.
- Bad: a mirror update requires its generated pull request to be validated and merged after a
  workcharter release.
- Neutral: tracker-bound skills are included as part of the bundle, but still require a
  workcharter-generated project and gain no standalone-support promise. Making those skills work
  standalone is a separate follow-up program.
- Neutral: `tools/install_skills.py` continues to serve users copying skills from a generated
  project.

### Confirmation

The mirror workflow validates generated files and opens its update pull request from a workcharter
release tag. The [installation guide](../../template/docs/dev/how-to/use-with-other-agents.md)
documents the bundle routes and the remaining tracker dependency; the
[standalone installer](../../template/tools/install_skills.py) remains available in generated
projects.

## More information

- [ADR 0002](0002-use-template-as-the-single-source.md)
- [ADR 0005](0005-keep-the-harness-tool-neutral.md)
- [ADR 0009](0009-declare-skill-dependencies-for-standalone-installation.md)
- [Workcharter skills mirror](https://github.com/nguyenquocduyloc/workcharter-skills)
- [Use the repo with other agent tools](../../template/docs/dev/how-to/use-with-other-agents.md)
- [Decision index](README.md)
