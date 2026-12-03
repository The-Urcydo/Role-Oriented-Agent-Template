---
title: Work items
type: meta
status: active
summary: One folder per unit of work holding its brief, which carries the item's record, and the role-owned files; created and moved only through the tools.
owner_role: orchestrator
---
# work/items/

```
<date>-<slug>/          full item
  brief.md              orchestrator: goal and acceptance criteria; its front matter is the item's record
                        (status, owner, next action, evidence, built_by, reviewed_by, review_tier)
  plan.md  tasks.md     orchestrator: approach and checklist (when needed)
  research.md           orchestrator: the answer to a question, with sources
  design.md             advisor
  review.md             reviewer (required for done at Tier 1 and 2)
  security-review.md    reviewer (when the brief requires a security review, and always at Tier 2)
  scratch/              git-ignored working notes
<date>-<slug>.md        light item: one file, the brief and the record
```

Create with `python3 tools/new_item.py <slug>`, move with `python3 tools/transition.py`. Which role writes which file is in `agents/ROSTER.md`.
