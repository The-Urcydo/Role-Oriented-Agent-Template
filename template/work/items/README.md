---
title: Work items
type: meta
status: active
summary: One folder per unit of work holding its handoff, brief and role-owned files; created and moved only through the tools.
owner_role: orchestrator
---
# work/items/

```
<date>-<slug>/          full item
  handoff.md            state, owner, next action (the only file every role reads)
  brief.md              orchestrator: goal and acceptance criteria
  plan.md  tasks.md     orchestrator: approach and checklist (when needed)
  research.md           orchestrator: the answer to a question, with sources
  design.md             advisor
  review.md             reviewer (required before verified or done)
  security-review.md    reviewer (when the brief requires a security review)
  scratch/              git-ignored working notes
<date>-<slug>.md        light item: one file, same front matter
```

Create with `python3 tools/new_item.py <slug>`, move with `python3 tools/transition.py`. Which role writes which file is in `agents/ROSTER.md`.
