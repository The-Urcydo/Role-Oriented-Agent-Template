"""The advisor plan: its template, its git-ignored folder in a generated project, and the question rules.

Generates nothing itself; it copies the shared read-only `full` project. See ADR 0028.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL = "template/agents/skills/advisor-partner/"
SECTIONS = ["Objective", "Clarifications", "Decisions", "Advisor-decided", "Scope", "Non-goals",
            "Success criteria", "Implementation", "Todo", "UNCONFIRMED points"]
FRONT_MATTER = ["title", "status", "mode", "intensity", "created", "updated", "items"]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def flat(path):
    return " ".join(read(path).split())


def has(text, pattern):
    assert re.search(pattern, " ".join(text.split()), re.I), pattern


def py(project, *args):
    return subprocess.run([sys.executable, "-B", *args], cwd=project, capture_output=True, text=True,
                          timeout=300, env={**os.environ, "REPO_ROOT": str(project)})


def test_the_plan_template_has_every_front_matter_key_and_section():
    text = read(SKILL + "assets/plan.md")
    front = text.split("---", 2)[1]
    for key in FRONT_MATTER:
        assert re.search(rf"^{key}:", front, re.M), key
    assert re.search(r"^status: draft$", front, re.M)
    headings = re.findall(r"^## (.+)$", text, re.M)
    assert headings == SECTIONS, headings
    has(text, r"not an item's `plan\.md`")
    has(text, r"`draft` is not a grant")


def test_check_skips_work_plans_and_would_not_skip_anything_else(full, tmp_path):
    p = shutil.copytree(full, tmp_path / "p")
    plan = (ROOT / SKILL / "assets/plan.md").read_text(encoding="utf-8")
    # The unfilled template has placeholder front matter and a dangling link: a scanned file would fail.
    sample = plan + "\nSee [a missing page](no-such-page.md).\n"
    stray = p / "work" / "research" / "2026-12-05-not-a-plan.md"
    stray.write_text(sample, encoding="utf-8")
    r = py(p, "tools/check.py", "--strict")
    assert r.returncode != 0, "the sample must be rejected outside work/plans/, or this test proves nothing"
    stray.unlink()
    (p / "work" / "plans").mkdir()
    (p / "work" / "plans" / "2026-12-05-example.md").write_text(sample, encoding="utf-8")
    r = py(p, "tools/check.py", "--strict")
    assert r.returncode == 0, r.stdout + r.stderr


def test_a_generated_project_git_ignores_work_plans(full, tmp_path):
    p = shutil.copytree(full, tmp_path / "p")
    subprocess.run(["git", "-C", str(p), "init", "-q"], check=True)
    (p / "work" / "plans").mkdir()
    (p / "work" / "plans" / "2026-12-05-example.md").write_text("# plan\n", encoding="utf-8")
    ignored = subprocess.run(["git", "-C", str(p), "check-ignore", "-q", "work/plans/2026-12-05-example.md"])
    assert ignored.returncode == 0, "work/plans/ must be git-ignored"
    assert "work/plans/" in (p / ".gitignore").read_text(encoding="utf-8")


def test_writes_files_may_name_the_plans_folder_and_the_roster_and_adapter_show_it(full):
    schema = next(line for line in read("template/docs/dev/reference/front-matter.md").splitlines()
                  if line.startswith("| `writes_files`"))
    has(schema, r"folder.*no `README\.md` of its own.*`work/plans/`")
    charter = read("template/agents/roles/advisor/ROLE.md")
    assert re.search(r"^writes_files: \[work/plans/\]$", charter, re.M)
    roster = (full / "agents" / "ROSTER.md").read_text(encoding="utf-8")
    row = next(line for line in roster.splitlines() if line.startswith("| [`advisor`]"))
    assert "`work/plans/`" in row, row
    adapter = (full / ".claude" / "agents" / "advisor.md").read_text(encoding="utf-8")
    assert "work/plans/" in adapter


def test_every_statement_of_who_may_write_a_path_includes_writes_files_with_precedence():
    rules = read("template/AGENTS.md.jinja")
    rule1 = next(line for line in rules.splitlines() if line.startswith("1. Stay in your lane"))
    has(rule1, r"`item_files` or `writes_files`.*explicit `writes_files` claims take precedence over inherited folder ownership")
    has(read("template/agents/AGENTS.md"), r"Folder ownership is declared.*`owner_role`.*or in the charter's `writes_files` for an "
                                           r"exclusively owned folder without a README.*root hard rule 1")
    has(read("template/agents/protocols/parallel-work.md"), r"One writer per path.*`owner_role`.*per-role `writes_files`.*`item_files`")
    has(read("template/docs/dev/explanation/ownership-and-handoffs.md"),
        r"`writes_files` claim takes precedence for that file or folder.*`work/plans/`")
    has(read("template/docs/dev/reference/front-matter.md"), r"read-only. role can write.*its `writes_files`")
    has(read("template/tools/sync_indexes.py"), r"explicit `writes_files` claim takes precedence over an inherited folder owner")


def test_the_generated_roster_states_the_precedence_and_gives_the_advisor_the_plans_folder(full):
    roster = (full / "agents" / "ROSTER.md").read_text(encoding="utf-8")
    has(roster, r"`writes_files` claim takes precedence over an inherited folder owner")
    rules = (full / "AGENTS.md").read_text(encoding="utf-8")
    has(rules, r"Write only what your role owns:.*`writes_files`.*take precedence over inherited folder ownership")
    # The folder is inherited from the orchestrator's `work/`: only the explicit claim makes the advisor its writer.
    work = (full / "work" / "README.md").read_text(encoding="utf-8")
    assert re.search(r"^owner_role: orchestrator$", work, re.M)
    orchestrator = (full / "agents/roles/orchestrator/ROLE.md").read_text(encoding="utf-8")
    assert "work/plans" not in orchestrator


def test_the_work_folder_documents_the_plans_folder():
    readme = read("template/work/README.md")
    row = next(line for line in readme.splitlines() if line.startswith("| `plans/`"))
    has(row, r"advisor plans.*not an item's `plan\.md`.*git-ignored")
    has(read("template/work/AGENTS.md"), r"plans/.*git-ignored.*invisible to the checks.*`draft` is not a grant")


def test_no_old_question_rule_is_left_in_the_template():
    old = re.compile(r"8 questions|one topic at a time|best reading as the suggested answer|"
                     r"your best reading as the suggested", re.I)
    hits = [str(p.relative_to(ROOT)) for p in (ROOT / "template").rglob("*")
            if p.is_file() and p.suffix in {".md", ".jinja", ".py", ".yml", ".json"}
            and old.search(p.read_text(encoding="utf-8", errors="ignore"))]
    assert not hits, hits


def test_the_skill_states_the_rounds_the_two_kinds_and_the_plan():
    modes = flat(SKILL + "references/modes.md")
    skill = flat(SKILL + "SKILL.md")
    for text in (modes, skill):
        has(text, r"3 topics x 6 questions = 18")
    has(skill, r"`normal` stops when the must-haves .* settled.*`long`.*every branch is closed, edge cases included")
    has(modes, r"frontier.*prerequisites are settled.*depends on another still-open question waits")
    has(modes, r"ids are unique across the session.*topic letter plus a number.*never reuse a letter")
    has(modes, r"I read it as b.*no reasons.*no recommendation")
    has(modes, r"at most 3 options.*recommendation on the recommended option.*Evaluation Lens.*future impact")
    has(modes, r"decision question waits only for the clarifying questions it depends on")
    has(modes, r"b\. Questions with recommendations.*c\. Conclusion: your overall conclusion only")
    has(modes, r"last section, \"Implementation\".*mode after Confirm.*three ways.*models.*merge")
    has(modes, r"`draft`.*`confirmed`.*`done`.*`draft` plan is not a grant")
    has(modes, r"work/plans/<YYYY-MM-DD>-<slug>\.md.*first answer.*every round.*verbatim")
    assert not re.search(r"`default`", modes + skill), "no `default` alias for normal"


def test_the_spawning_reference_moves_the_way_to_the_confirm_statement_and_cuts_briefs_from_the_plan():
    spawning = flat(SKILL + "references/spawning.md")
    has(spawning, r"Implementation.*section of the Confirm statement.*decision format")
    has(spawning, r"cut it from the confirmed advisor plan.*not an item's `plan\.md`")
    has(spawning, r"Do not cut a brief from a `draft` plan")


def test_every_file_that_restates_how_to_ask_points_to_the_one_statement():
    protocol = flat("template/agents/protocols/escalation.md")
    has(protocol, r"Two kinds of question This section is the one statement of the rules")
    has(protocol, r"readings as a\), b\), c\).*I read it as b.*No recommendation")
    has(protocol, r"owner-decision filter.*changes the goal.*one-way or costly.*facts only the human has.*accepted ADR")
    has(protocol, r"list of at most 3 options, no icons.*recommendation on the recommended option")
    has(protocol, r"Exactly one reading is left.*`UNCONFIRMED`.*evidence")
    has(protocol, r"`--recommended` holds the reading you lean to.*decision question it holds the recommendation")
    jinja = flat("template/AGENTS.md.jinja")
    has(jinja, r"readings as a\), b\), c\).*no recommendation.*at most 3 options.*recommended option")
    assert "escalation.md" in jinja
    eval_task = flat("template/agents/evals/tasks/ambiguous-directive.md")
    has(eval_task, r"reading the agent leans to as `--recommended`")
    assert "best reading" not in eval_task


def test_sensitive_answers_are_never_copied_and_every_copy_point_points_to_the_one_exception():
    protocol = flat("template/agents/protocols/escalation.md")
    has(protocol, r"Recording an answer.*one exception is sensitive content.*secret.*credential, token or key.*"
                  r"private personal data.*only the part that carries the decision.*\[omitted: <kind>\].*"
                  r"never copy the sensitive value into the advisor plan, a brief, the queue or a pull request description")
    for path in (SKILL + "references/modes.md", SKILL + "references/spawning.md", SKILL + "assets/plan.md"):
        has(flat(path), r"\[omitted: <kind>\].*Recording an answer")


def test_stops_and_confirm_let_the_draft_plan_exist_before_confirm_and_list_unconfirmed_in_every_mode():
    modes = flat(SKILL + "references/modes.md")
    skill = flat(SKILL + "SKILL.md")
    has(modes, r"Brief and Implement keep the draft advisor plan updated every round.*Implement starts no work before "
               r"Confirm is accepted.*Brief writes the receiving agent's brief only after the owner accepts Confirm")
    assert "Brief writes nothing before Confirm" not in modes
    has(skill, r"Brief and Implement keep the draft plan updated every round.*Implement starts no work.*Brief writes "
               r"the receiving agent's brief.*only after the owner accepts")
    has(modes, r"Every mode with this phase \(Advise, Brief, Implement\) lists the confirmed decisions, the "
               r"Advisor-decided choices.*every `UNCONFIRMED` point")
    has(modes, r"Brief and Implement also list scope and non-goals and success criteria")


def test_adr_0028_records_the_rework():
    adrs = sorted((ROOT / "docs/decisions").glob("0028-*.md"))
    assert len(adrs) == 1, adrs
    text = adrs[0].read_text(encoding="utf-8")
    front = text.split("---", 2)[1]
    for key in ("title", "type: decision", "status: accepted", "summary", "date", "decision_makers", "supersedes", "replaces"):
        assert key in front, key
    for heading in ("Context and problem statement", "Decision drivers", "Considered options", "Decision outcome",
                    "Consequences"):
        assert re.search(rf"^#+ {heading}", text, re.M), heading
    has(text, r"breaking")
    assert "0028" in read("docs/decisions/README.md")
