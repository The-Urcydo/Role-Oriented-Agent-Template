---
title: Context budget and why AGENTS.md is short
type: explanation
status: active
summary: How the harness loads context, how to measure its startup budget, and what fixture and model trials can establish.
---
# Context budget and why AGENTS.md is short

## What gets read

1. Start with root `AGENTS.md` for standing rules and commands. The project checker caps it at 100 lines and the template tests cap the shipped version at 60. Nested `AGENTS.md` files have a 60-line limit and apply when working in their folders. The separate maintainer root instructions also have a 100-line design cap.
2. Open `agents/README.md` and the relevant indexes to choose what to read next. The one-sentence summaries in `docs/INDEX.md` help agents find the right document without opening each one.
3. Open the charter for the role you are taking and the protocols and docs that govern the task. Skill names and descriptions advertise procedures. When the task calls for a skill, open its body, then its references, scripts or assets as needed. The checker warns above 40 trimmed body lines.

The Claude adapter has a separate cost. A Claude subagent preloads the full text of each eligible skill listed by that role alone. User-invoked skills are excluded from preload. Consult [adapter behavior](../../template/agents/adapters/README.md#claude-code-tool-limits-models-skills-and-descriptions) and the [role and skill design](design-rationale.md#3-charters-route-and-skills-carry-procedures) when changing that routing.

## Fixed builder probe

The inclusive ceiling is **15,000 B**, applied only to the full-profile, single-layout builder probe below. The startup measure adds four parts. Count the physical serialized `description:` line including its final LF for each source skill. Use one builder charter. Generated adapters, skill bodies, other charters and on-demand docs sit outside the total.

| Part | Frozen predecessor | Merged base and docs refresh |
|---|---:|---:|
| Root `AGENTS.md` | 4,600 B (50 lines) | 4,600 B (50 lines) |
| `agents/README.md` | 4,014 B (46 lines) | 4,016 B (46 lines) |
| Source skill description lines | 2,051 B (9 skills) | 2,415 B (11 skills) |
| Builder charter | 2,604 B | 2,313 B |
| **Startup total** | **13,269 B** | **13,344 B** |

Base is `dfe2961a6a8811e827b2d1ef9daea5220cc876ae`. The signed change from the frozen predecessor is **+75 B (+0.57%)**. The docs refresh adds **0 B** to startup and leaves **656 B** of headroom. Counting decoded description values alone gives 13,143 B and 13,190 B respectively, a different measure. All eight charters take 20,430 B and 20,156 B respectively. The complete source skill files total 15,175 B and 26,767 B, including front matter. Their trimmed bodies have 130 and 296 lines respectively. The longest body in the merged set is 34 lines.

The separate generated-root grant pointer is projected to add 154 B, for 13,498 B if other inputs stay fixed. Measure the resulting tree when that change lands.

Four-role roster ([ADR 0018](../decisions/0018-fold-the-harness-into-four-roles.md)): the same probe on the tree that folds the harness into four roles measures **14,604 B**: root `AGENTS.md` 4,827 B, `agents/README.md` 4,370 B, 13 source skill descriptions 3,017 B and the builder charter 2,390 B. The tree before it measured 14,234 B with the same method (13 skills; the table above counts 11), already above the former 14,000 B ceiling, so the roster change adds 370 B. The ceiling is raised to 15,000 B for this change (the table above and the reproduce script use it). The roster has four charters now; "all eight charters" above measures the earlier roster.

Six-state lifecycle ([lifecycle protocol](../../template/agents/protocols/lifecycle.md)): the change that deletes `write-handoff` and `handoff.md`, replaces the nine-status dispatch table with six states and adds the `memory/` pointer measures **14,887 B**: root `AGENTS.md` 5,070 B, `agents/README.md` 4,448 B, 12 source skill descriptions 2,814 B and the builder charter 2,555 B. That is 283 B above the four-role tree: the `write-handoff` description (203 B) and the shorter table are paid back by the memory line, the `--tier` flag, the docs-before-review sentences, the Tier 0 step of the builder and the longer front-matter reading list. The target of getting back under 14,000 B is not met (887 B over), so the ceiling stays at 15,000 B; a later change has to cut pre-existing startup text to lower it.

Merge policy question ([ADR 0019](../decisions/0019-retire-the-migration-promise-and-add-a-merge-policy.md)): rule 8 of the generated root `AGENTS.md` and the `merge-work` description now depend on the policy. The same probe measures **14,997 B** with `merge_policy=agent` (root `AGENTS.md` 5,168 B, `agents/README.md` 4,447 B, 12 source skill descriptions 2,827 B and the builder charter 2,555 B) and **14,969 B** with `owner` (root `AGENTS.md` 5,140 B). That is 110 B and 82 B above the six-state tree. The `agent` rule is the longer one: it names the gate; both rules link the policy page. The ceiling stays at 15,000 B with 3 B of headroom for `agent`: the next change to startup text has to cut elsewhere first.

Release cleanup before v0.2.0: with 3 B of headroom any startup addition would break the ceiling, so it is raised to 16,000 B. Startup text is unchanged (still 14,997 B with `agent`). Cutting pre-existing startup text to win back headroom is left to its own change.

On 2026-12-02 the full builder probe measured **13,731 B** with `merge_policy=agent`, down 1,257 B from 14,988 B. Its root `AGENTS.md` was 5,056 B, `agents/README.md` was 3,302 B, the 12 source skill description lines were 2,818 B and the builder charter was 2,555 B. With `merge_policy=owner` it measured **13,703 B**, down 1,257 B from 14,960 B. Its root `AGENTS.md` was 5,028 B, `agents/README.md` was 3,302 B, the 12 source skill description lines were 2,818 B and the builder charter was 2,555 B. The root instructions are shorter, dispatch details live in the lifecycle protocol and role charters, and session setup lives in the adapter guide.

Routing agent merges through the shipped guard ([ADR 0022](../decisions/0022-route-agent-merges-through-the-shipped-guard.md)): on 2026-12-03 rule 8 of the `agent` root `AGENTS.md` points to the merge-guard recipe, taken from the default branch, when that branch has `tools/merge_guarded.py` (shipping the tool itself, [ADR 0021](../decisions/0021-ship-a-merge-guard-to-generated-projects.md), changed no startup file). The full builder probe measures **13,881 B** with `merge_policy=agent`, up 150 B from 13,731 B: root `AGENTS.md` 5,206 B, `agents/README.md` 3,302 B, the 12 source skill description lines 2,818 B and the builder charter 2,555 B. With `merge_policy=owner` it is unchanged at **13,703 B** (root `AGENTS.md` 5,028 B). The headroom under 15,000 B is 1,119 B and 1,297 B. The merge-guard bootstrap, the merge-policy check, the recipe, the reviewed-files manifest and reconcile blocks, and the manual gate live in `merge-work`, its GitHub reference and `orchestrate-work`'s review-tiers reference, outside the startup read set, so they add nothing to either number.

Item-flow text and brief templates: on 2026-12-04 the full builder probe measures **14,130 B** with `merge_policy=agent` and **13,952 B** with `owner`, up 249 B from the 13,881 B and 13,703 B above. All of it is the item-flow text that merged in between (the docs-ready hand-over, criteria copied verbatim, the tier owner; the paragraph above was measured before it): the builder charter grew from 2,555 B to 2,795 B and `agents/README.md` from 3,302 B to 3,311 B. Root `AGENTS.md` (5,206 B and 5,028 B) and the 12 source skill description lines (2,818 B) did not change. The two brief templates, `assets/builder-brief.md` (3,509 B) and `assets/reviewer-brief.md` (4,534 B) in `orchestrate-work`, add 0 B to startup: an orchestrator reads them only when it briefs an agent. They replace the field lists in `references/briefs.md` of `orchestrate-work` (4,593 B to 3,164 B) and in `references/spawning.md` of `advisor-partner` (4,915 B to 5,235 B: the file now also says how to adapt a template for an orchestrator or a sub-advisor), so a brief has one source. The two skill bodies grew by 368 B and 37 B (pointers to the templates) and sit outside the startup measure. The headroom under 15,000 B is 870 B for `agent` and 1,048 B for `owner`.

Tier 2 lens and no-item merges: on 2026-12-04 the full builder probe measures **14,265 B** with `merge_policy=agent` and **14,087 B** with `merge_policy=owner`, up 135 B from the 14,130 B and 13,952 B above. PR #53 (the Tier 2 security lens and its pointers) and #56 (who asks the owner, grants never relayed, the floor under both policies, `merge-work` model-invoked) account for the difference; #50 and #55 are already counted in the paragraph above, and this cleanup changes no startup text. Root `AGENTS.md` is 5,284 B with `agent` and 5,106 B with `owner` (up 78 B each: the spawned-agent report line and "or from another agent" twice), and the 12 source skill description lines are 2,875 B (up 57 B: `merge-work` now covers a pull request with no item and `review-security` names Tier 2). `agents/README.md` (3,311 B) and the builder charter (2,795 B) did not change. The headroom under 15,000 B is 735 B for `agent` and 913 B for `owner`.

### Reproduce

Use Python 3.13 and Copier 9.19.1. Set `source` to a clean checkout of the frozen predecessor at `29fe0f3d9ebe3d8b519b802b1712f3d5dc44650f` or the selected template commit at `HEAD`. Use a fresh destination `probe` outside that checkout. The historical probe passed a different description key, so the template rendered its default placeholder. Pass the effective value explicitly.

```bash
python3 -B -m copier copy --trust --vcs-ref HEAD --defaults \
  --data project_name=probe --data profile=full --data layout=single \
  --data 'description=TODO describe this project in one sentence' \
  --data enable_claude_adapter=true --data license=none \
  --data copyright_year=2026 "$source" "$probe"
(cd "$probe" && python3 -B tools/check.py --strict)
```

Run the measurement on the fresh output. The frozen predecessor has source skills in two locations, accounted for by the path match.

```bash
python3 -B - "$probe" <<'PY'
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
parts = ("AGENTS.md", "agents/README.md", "agents/roles/builder/ROLE.md")
sizes = {part: (root / part).stat().st_size for part in parts}
source = re.compile(r"agents/(?:roles/[^/]+/)?skills/[^/]+/SKILL\.md")
descriptions = {}
for path in sorted((root / "agents").rglob("SKILL.md")):
    relative = path.relative_to(root).as_posix()
    if not source.fullmatch(relative):
        continue
    header = re.match(rb"\A---\n(.*?)\n---\n", path.read_bytes(), re.DOTALL)
    assert header, relative
    lines = re.findall(rb"^description:[^\r\n]*\n", header[1] + b"\n", re.MULTILINE)
    assert len(lines) == 1, relative
    descriptions[relative] = len(lines[0])
assert descriptions, "no source skill descriptions"
total = sum(sizes.values()) + sum(descriptions.values())
print("Startup files:", sizes)
print("Description lines:", descriptions)
print(f"Startup bytes: {total:,} ({total - 13269:+,} B from baseline)")
if total > 15000:
    raise SystemExit("Builder probe exceeds 15,000 B")
PY
```

## What the evidence covers

The probe estimates a read set from files. The rough conversion of four bytes per token puts 13,344 B near 3,300 tokens. Actual model tokenization, client instructions and runtime loads need separate measurement.

Gloaguen et al. found higher inference cost and no general task success gain in their benchmark. Lulla et al. observed a runtime and token efficiency association in a different setup. [Gloaguen et al.](https://arxiv.org/abs/2602.11988v3), [Lulla et al.](https://arxiv.org/abs/2601.20404v2).

A small predecessor trial on 2026-11-14 and 2026-11-15 used DeepSeek V4.1 Flash as planner, builder and judge. A structured brief clarified the read order and the return contract. Planner token use was about 1.3 times baseline on the applicable tasks, and repository-file reads did not fall. The raw runs were unavailable for rerun. Use the result as directional evidence for explicit read order and verification, with the amount of detail set by the task. The trial write-up is `docs/explanation/context-engineering.md` at frozen commit `c94ca6d679c69ceb80772ff3055eaffd6862781c`.

With the `evals` module present, run `python3 -B tools/eval_harness.py --verify-fixtures` to verify the golden reference outcomes in disposable sandboxes. Those checks exercise fixture behavior. Record any actual before-and-after model runs separately, with the model, task and observed outcome, or record that they were not run.

Record landing and builder self-review: on 2026-12-04 the full builder probe measures **14,550 B** with `merge_policy=agent` and **14,373 B** with `owner`, up 285 B and 286 B from the 14,265 B and 14,087 B above. PR #59 (ADR 0024, record landing) added 95 B and 96 B, and the builder's self-review step in its charter adds 190 B (the builder charter, `review-work` steps 1 and 3–6 run on its own diff before the docs hand-over). The self-review details live in the builder brief template, outside the startup read set. The headroom under 15,000 B is 450 B for `agent` and 627 B for `owner`.
