"""Tests for tools/merge_guarded.py. Standard library only.

In this repository the file lives in root-level `tool-tests/`; the root suite copies it into a generated
project that has the `github` module, as `tools/tests/`, and runs it there. Every test drives the guard
with a fake `gh` (the guard's one call wrapper), so no test reaches GitHub and none can merge anything.
"""
from __future__ import annotations

import base64
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
# In a generated project this file is copied to tools/tests/; in this repo it lives in tool-tests/.
ROOT = HERE.parents[1] if HERE.parent.name == "tools" else HERE.parent
if not (ROOT / "tools" / "merge_guarded.py").is_file():
    raise unittest.SkipTest("this project has no tools/merge_guarded.py (the github module is not installed)")
sys.path.insert(0, str(ROOT / "tools"))

import merge_guarded  # noqa: E402
from merge_guarded import GhResult, Guard  # noqa: E402

REPO = "acme/widget"
API = f"repos/{REPO}"
HEAD = "0123456789abcdef0123456789abcdef01234567"
OTHER = "9999999999999999999999999999999999999999"
MERGE = "fedcba9876543210fedcba9876543210fedcba98"
DEFAULT_SHA = "1234567890abcdef1234567890abcdef12345678"
BRANCH = "feature/x"
SENSITIVE = (ROOT / "agents" / "sensitive-paths.txt").read_text(encoding="utf-8")
ANSWERS = "_commit: v1.0.0\n_src_path: gh:example/template\nmerge_policy: {policy}\nprofile: full\nproject_name: x\n"
NOT_FOUND = {"__status__": 1, "__stderr__": "gh: Not Found (HTTP 404)\n"}
WRITE_FLAGS = ("-X", "--method", "-f", "-F", "--field", "--raw-field", "--input")


def contents(path: str, text: str, **over) -> dict:
    value = {"type": "file", "path": path, "encoding": "base64",
             "content": base64.encodebytes(text.encode("utf-8")).decode("ascii")}
    value.update(over)
    return value


def pull_request(**over) -> dict:
    value = {"number": 7, "state": "open", "draft": False, "title": "Add the widget",
             "base": {"ref": "main", "repo": {"full_name": REPO}},
             "head": {"sha": HEAD, "ref": BRANCH, "label": f"acme:{BRANCH}", "repo": {"full_name": REPO}},
             "mergeable_state": "clean"}
    value.update(over)
    return value


def changed(name: str = "README.md", additions: int = 1, deletions: int = 0, status: str = "modified",
            previous: str | None = None) -> dict:
    value = {"filename": name, "additions": additions, "deletions": deletions, "status": status}
    if previous is not None:
        value["previous_filename"] = previous
    return value


def run(name: str = "check", status: str = "completed", conclusion: str | None = "success", run_id: int = 1,
        app: int = 15368) -> dict:
    return {"name": name, "status": status, "conclusion": conclusion, "id": run_id, "app": {"id": app}}


def review(state: str = "success", description: str = "tier=2 reviewer=openai/gpt-5", status_id: int = 1,
           context: str = "agent-review") -> dict:
    return {"id": status_id, "context": context, "state": state, "description": description}


class FakeGh:
    """Answers `gh` calls from routes keyed by the exact call; records every call."""

    def __init__(self, routes: dict[str, list]):
        self.routes = routes
        self.calls: list[list[str]] = []
        self.counts: dict[str, int] = {}

    @staticmethod
    def key(args: list[str]) -> str:
        if args[:2] == ["repo", "view"]:
            return "repo view"
        return next((a for a in args if a.startswith("repos/")), " ".join(args))

    def __call__(self, args: list[str]) -> GhResult:
        self.calls.append(list(args))
        key = self.key(args)
        if key not in self.routes:
            return GhResult(1, "", f"fake gh: no route for {key}\n")
        responses = self.routes[key]
        index = self.counts.get(key, 0)
        self.counts[key] = index + 1
        item = responses[min(index, len(responses) - 1)]
        if isinstance(item, dict) and "__status__" in item:
            return GhResult(item["__status__"], item.get("__stdout__", ""), item.get("__stderr__", ""))
        if isinstance(item, dict) and "__raw__" in item:
            return GhResult(0, item["__raw__"], "")
        if "--paginate" in args:
            return GhResult(0, "".join(json.dumps(page) for page in item), "")
        return GhResult(0, json.dumps(item), "")

    @property
    def writes(self) -> list[list[str]]:
        out = []
        for call in self.calls:
            if call[:1] != ["api"] or any(t == f or t.startswith(f + "=") for t in call for f in WRITE_FLAGS):
                if call[:2] != ["repo", "view"]:
                    out.append(call)
        return out


def scenario(*, policy: str = "agent", prs=None, files=None, checks=None, statuses=None, merge=None,
             commit=None, main_checks=None, branch=None, answers=None, sensitive=None,
             github_sensitive=None, default_ref=None) -> dict[str, list]:
    files = files if files is not None else [changed()]
    return {
        "repo view": [{"nameWithOwner": REPO, "defaultBranchRef": {"name": "main"}}],
        f"{API}/pulls/7": prs if prs is not None else [pull_request()],
        f"{API}/pulls/7/files?per_page=100": [[files]],
        f"{API}/git/ref/heads/main": [default_ref if default_ref is not None
                                      else {"ref": "refs/heads/main", "object": {"sha": DEFAULT_SHA, "type": "commit"}}],
        f"{API}/contents/.copier-answers.yml?ref={DEFAULT_SHA}": [
            answers if answers is not None else contents(".copier-answers.yml", ANSWERS.format(policy=policy))],
        f"{API}/contents/.github/sensitive-paths.txt?ref={DEFAULT_SHA}": [
            github_sensitive if github_sensitive is not None else NOT_FOUND],
        f"{API}/contents/agents/sensitive-paths.txt?ref={DEFAULT_SHA}": [
            sensitive if sensitive is not None else contents("agents/sensitive-paths.txt", SENSITIVE)],
        f"{API}/commits/{HEAD}/check-runs?per_page=100": [[{"total_count": 1, "check_runs": checks or [run()]}]],
        f"{API}/commits/{HEAD}/status?per_page=100": [{"state": "success",
                                                       "statuses": statuses if statuses is not None else [review()]}],
        f"{API}/pulls/7/merge": [merge if merge is not None else {"merged": True, "sha": MERGE, "message": "merged"}],
        f"{API}/commits/{MERGE}": [commit if commit is not None else {"parents": [{"sha": OTHER}, {"sha": HEAD}]}],
        f"{API}/git/ref/heads/{BRANCH}": branch if branch is not None else [NOT_FOUND],
        f"{API}/commits/{MERGE}/check-runs?per_page=100": [[{"check_runs": main_checks or [run()]}]],
    }


class GuardTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="guard-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))

    def guard(self, routes: dict | None = None, *, reviewed: list[str] | None = None, args: list[str] | None = None,
              env: dict | None = None):
        routes = routes if routes is not None else scenario()
        if args is None:
            names = reviewed if reviewed is not None else [
                f["filename"] for f in routes[f"{API}/pulls/7/files?per_page=100"][0][0]]
            listing = self.tmp / "reviewed-files.txt"
            listing.write_text("".join(f"{n}\n" for n in sorted(names)), encoding="utf-8")
            args = ["7", HEAD, str(listing)]
        fake = FakeGh(routes)
        out, err = io.StringIO(), io.StringIO()
        knobs = {"MERGEABLE_POLLS": "2", "MERGEABLE_SLEEP": "0", "MAIN_CI_POLLS": "2", "MAIN_CI_SLEEP": "0",
                 "BRANCH_DELETE_POLLS": "2", "BRANCH_DELETE_SLEEP": "0", **(env or {})}
        code = Guard(gh=fake, sleep=lambda seconds: None, environ=knobs, out=out, err=err).run(args)
        return code, out.getvalue(), err.getvalue(), fake

    def assertMerged(self, result):
        code, out, err, fake = result
        self.assertEqual(code, 0, err)
        self.assertIn("DONE: #7 merged", out)
        self.assertEqual(len(fake.writes), 1, fake.writes)
        return fake.writes[0]

    def assertRefused(self, result, needle: str):
        code, out, err, fake = result
        self.assertEqual(code, 2, f"exit {code}\n{out}\n{err}")
        self.assertIn("REFUSE:", err)
        self.assertIn(needle, err)
        self.assertEqual(fake.writes, [], "a refused merge must not write anything")

    def assertExit(self, result, code: int, needle: str, *, merged: bool):
        got, out, err, fake = result
        self.assertEqual(got, code, f"{out}\n{err}")
        self.assertIn(needle, err)
        self.assertEqual(len(fake.writes), 1 if merged else 0, fake.writes)
        if merged:
            self.assertTrue(fake.writes[0][3].endswith("/pulls/7/merge"))


class HappyPathTests(GuardTestCase):
    def test_a_reviewed_pr_merges_with_a_pinned_merge_commit_and_the_policy_trailer(self):
        call = self.assertMerged(self.guard())
        self.assertEqual(call[:4], ["api", "-X", "PUT", f"{API}/pulls/7/merge"])
        self.assertIn("merge_method=merge", call)
        self.assertIn(f"sha={HEAD}", call)
        message = next(a for a in call if a.startswith("commit_message=")).split("=", 1)[1]
        self.assertEqual(message, "Add the widget\n\nMerged-under: merge_policy=agent")
        title = next(a for a in call if a.startswith("commit_title=")).split("=", 1)[1]
        self.assertEqual(title, f"Merge pull request #7 from acme/{BRANCH}")

    def test_under_owner_it_merges_and_says_it_cannot_verify_the_grant(self):
        code, out, err, fake = result = self.guard(scenario(policy="owner"))
        call = self.assertMerged(result)
        self.assertIn("cannot verify the owner's grant", out)
        self.assertTrue(next(a for a in call if a.startswith("commit_message=")).endswith("merge_policy=owner"))

    def test_the_repository_comes_from_gh_repo_view(self):
        code, out, err, fake = result = self.guard()
        self.assertMerged(result)
        self.assertEqual(fake.calls[0], ["repo", "view", "--json", "nameWithOwner,defaultBranchRef"])
        self.assertTrue(all(FakeGh.key(c).startswith(f"{API}/") for c in fake.calls[1:]), fake.calls)

    def test_the_guard_never_posts_a_status_or_approves(self):
        code, out, err, fake = result = self.guard()
        self.assertMerged(result)
        for call in fake.calls:
            joined = " ".join(call)
            self.assertNotIn("/statuses/", joined)
            self.assertNotIn("/reviews", joined)
            self.assertNotIn("pr review", joined)
        source = (ROOT / "tools" / "merge_guarded.py").read_text(encoding="utf-8")
        for needle in ("/statuses/", "/reviews", "secrets", '"-F"', '"POST"'):
            self.assertNotIn(needle, source)
        self.assertEqual(source.count('"-X"'), 1, "the merge call is the guard's only write")

    def test_help_exits_zero(self):
        code, out, err, fake = self.guard(args=["--help"])
        self.assertEqual(code, 0, err)
        self.assertIn("Exit codes", out)
        self.assertEqual(fake.calls, [])


class UsageTests(GuardTestCase):
    def test_usage_errors_exit_2(self):
        missing = str(self.tmp / "none.txt")
        listing = self.tmp / "r.txt"
        listing.write_text("README.md\n")
        for args in ([], ["seven", HEAD, str(listing)], ["7", "abc", str(listing)], ["7", HEAD.upper(), str(listing)],
                     ["7", HEAD, missing], ["7", HEAD, str(listing), "extra"], ["-7", HEAD, str(listing)]):
            code, out, err, fake = self.guard(args=args)
            self.assertEqual(code, 2, (args, err))
            self.assertIn("REFUSE:", err)
            self.assertEqual(fake.calls, [], args)

    def test_a_bad_poll_setting_is_refused(self):
        for name, value in (("MERGEABLE_POLLS", "0"), ("MAIN_CI_POLLS", "x"), ("BRANCH_DELETE_POLLS", "-1"),
                            ("MERGEABLE_SLEEP", "soon")):
            self.assertRefused(self.guard(env={name: value}), name)


class PullRequestTests(GuardTestCase):
    def test_a_closed_pr_is_refused(self):
        self.assertRefused(self.guard(scenario(prs=[pull_request(state="closed")])), "the PR is not open")

    def test_a_draft_is_refused(self):
        self.assertRefused(self.guard(scenario(prs=[pull_request(draft=True)])), "the PR is a draft")

    def test_a_fork_head_is_refused(self):
        pr = pull_request(head={"sha": HEAD, "ref": BRANCH, "label": f"evil:{BRANCH}", "repo": {"full_name": "evil/widget"}})
        self.assertRefused(self.guard(scenario(prs=[pr])), "not a branch of acme/widget")

    def test_a_deleted_head_repository_is_refused(self):
        pr = pull_request(head={"sha": HEAD, "ref": BRANCH, "repo": None})
        self.assertRefused(self.guard(scenario(prs=[pr])), "<deleted>")

    def test_the_repository_name_is_compared_without_case(self):
        pr = pull_request(head={"sha": HEAD, "ref": BRANCH, "label": f"acme:{BRANCH}", "repo": {"full_name": "ACME/Widget"}})
        self.assertMerged(self.guard(scenario(prs=[pr])))

    def test_a_base_other_than_the_default_branch_is_refused(self):
        self.assertRefused(self.guard(scenario(prs=[pull_request(base={"ref": "develop"})])), "not the default branch main")

    def test_the_default_branch_comes_from_gh_repo_view(self):
        routes = scenario(prs=[pull_request(base={"ref": "trunk"})])
        routes["repo view"] = [{"nameWithOwner": REPO, "defaultBranchRef": {"name": "trunk"}}]
        routes[f"{API}/git/ref/heads/trunk"] = routes.pop(f"{API}/git/ref/heads/main")
        self.assertMerged(self.guard(routes))

    def test_a_moved_head_is_refused(self):
        pr = pull_request(head={"sha": OTHER, "ref": BRANCH, "repo": {"full_name": REPO}})
        self.assertRefused(self.guard(scenario(prs=[pr])), f"not the reviewed {HEAD}")

    def test_mergeable_state_is_polled_until_clean(self):
        code, out, err, fake = result = self.guard(scenario(prs=[pull_request(mergeable_state="unknown"),
                                                                 pull_request(mergeable_state="clean")]))
        self.assertMerged(result)
        self.assertEqual(fake.counts[f"{API}/pulls/7"], 2)

    def test_mergeable_state_that_stays_unknown_is_refused(self):
        self.assertRefused(self.guard(scenario(prs=[pull_request(mergeable_state=None)])), "mergeable_state is null")

    def test_a_dirty_or_blocked_mergeable_state_is_refused(self):
        for state in ("dirty", "blocked", "behind", "unstable"):
            self.assertRefused(self.guard(scenario(prs=[pull_request(mergeable_state=state)])),
                               f"mergeable_state is {state}, not clean")


class FileListTests(GuardTestCase):
    def test_a_file_added_after_review_is_refused(self):
        routes = scenario(files=[changed(), changed("docs/b.md")])
        self.assertRefused(self.guard(routes, reviewed=["README.md"]), "differs from the reviewed list")

    def test_a_file_dropped_after_review_is_refused(self):
        self.assertRefused(self.guard(reviewed=["README.md", "docs/b.md"]), "differs from the reviewed list")

    def test_the_reviewed_order_does_not_matter(self):
        files = [changed("b.md"), changed("a.md")]
        listing = self.tmp / "r.txt"
        listing.write_text("b.md\na.md\n")
        self.assertMerged(self.guard(scenario(files=files), args=["7", HEAD, str(listing)]))

    def test_a_pr_at_the_file_list_cap_is_refused(self):
        files = [changed(f"docs/{i:04}.md") for i in range(3000)]
        self.assertRefused(self.guard(scenario(files=files)), "3000 or more files")

    def test_a_file_name_with_a_line_break_is_refused(self):
        for name in ("docs/a\nb.md", "docs/a\rb.md"):
            self.assertRefused(self.guard(scenario(files=[changed(name)]), reviewed=["x"]), "newline or carriage return")

    def test_paginated_files_are_all_read(self):
        routes = scenario()
        routes[f"{API}/pulls/7/files?per_page=100"] = [[[changed("a.md")], [changed("b.md")]]]
        self.assertMerged(self.guard(routes, reviewed=["a.md", "b.md"]))


class TrustedSourceTests(GuardTestCase):
    def test_policy_and_sensitive_list_come_from_the_default_branch_even_when_the_pr_changes_them(self):
        # The PR rewrites both files, and the local checkout holds a broken copy of each; the guard reads neither.
        files = [changed(".copier-answers.yml", 1, 1), changed("agents/sensitive-paths.txt", 0, 40)]
        local = self.tmp / "checkout"
        (local / "agents").mkdir(parents=True)
        (local / ".copier-answers.yml").write_text("merge_policy: anyone\n")
        (local / "agents" / "sensitive-paths.txt").write_text("")
        cwd = os.getcwd()
        os.chdir(local)
        try:
            code, out, err, fake = result = self.guard(scenario(files=files))
        finally:
            os.chdir(cwd)
        self.assertMerged(result)
        self.assertIn("merge_policy=agent", out)
        reads = [FakeGh.key(c) for c in fake.calls if "/contents/" in FakeGh.key(c)]
        self.assertTrue(reads and all(r.endswith(f"?ref={DEFAULT_SHA}") for r in reads), reads)
        self.assertFalse(any(HEAD in r for r in reads))

    def test_the_trusted_tier_floor_ignores_a_weakened_list_in_the_pr(self):
        # The PR empties the sensitive list; the floor still comes from the default branch, so tier=1 is too low.
        files = [changed("agents/sensitive-paths.txt", 0, 40)]
        self.assertRefused(self.guard(scenario(files=files, statuses=[review(description="tier=1 reviewer=a/b")])),
                           "below the computed floor 2")

    def test_a_missing_answers_file_is_refused(self):
        self.assertRefused(self.guard(scenario(answers=NOT_FOUND)), "merge policy is unknown")

    def test_an_invalid_policy_is_refused(self):
        bad = ("merge_policy: anyone\n", "merge_policy:\n", "project_name: x\n", "  merge_policy: agent\n",
               "merge_policy: agent\nmerge_policy: owner\n", "merge_policy: agent # comment\n",
               "merge_policy: Agent\n")
        for text in bad:
            routes = scenario(answers=contents(".copier-answers.yml", text))
            self.assertRefused(self.guard(routes), "merge_policy")

    def test_a_quoted_policy_is_accepted(self):
        self.assertMerged(self.guard(scenario(answers=contents(".copier-answers.yml", "merge_policy: 'agent'\n"))))

    def test_an_answers_path_that_is_not_a_regular_file_is_refused(self):
        for item in (contents(".copier-answers.yml", "merge_policy: agent\n", type="symlink"),
                     contents("other.yml", "merge_policy: agent\n"),
                     [contents(".copier-answers.yml", "merge_policy: agent\n")]):
            self.assertRefused(self.guard(scenario(answers=item)), "not a regular file")

    def test_an_empty_sensitive_list_is_refused(self):
        for text in ("", "# only a comment\n\n"):
            routes = scenario(sensitive=contents("agents/sensitive-paths.txt", text))
            self.assertRefused(self.guard(routes), "is empty")

    def test_a_missing_sensitive_list_is_refused(self):
        self.assertRefused(self.guard(scenario(sensitive=NOT_FOUND)), "no sensitive-path list")

    def test_a_github_sensitive_list_wins_as_in_review_tier(self):
        routes = scenario(files=[changed("docs/x.md")], statuses=[review(description="tier=0 reviewer=a/b")],
                          github_sensitive=contents(".github/sensitive-paths.txt", "docs/\n"))
        self.assertRefused(self.guard(routes), "below the computed floor 2")

    def test_a_failed_trusted_read_exits_1(self):
        failure = {"__status__": 1, "__stderr__": "gh: Server Error (HTTP 500)\n"}
        for key in ("answers", "sensitive"):
            code, out, err, fake = self.guard(scenario(**{key: failure}))
            self.assertEqual(code, 1, err)
            self.assertIn("HTTP 500", err)
            self.assertEqual(fake.writes, [])

    def test_an_unresolvable_default_branch_exits_1(self):
        code, out, err, fake = self.guard(scenario(default_ref={"object": {"sha": "nope"}}))
        self.assertEqual(code, 1, err)
        self.assertEqual(fake.writes, [])


class CheckTests(GuardTestCase):
    def test_a_pending_required_check_is_refused(self):
        self.assertRefused(self.guard(scenario(checks=[run(status="in_progress", conclusion=None)])), "not completed")

    def test_a_failed_required_check_is_refused(self):
        self.assertRefused(self.guard(scenario(checks=[run(conclusion="failure")])), "check (completed failure)")

    def test_a_failed_other_check_is_refused(self):
        self.assertRefused(self.guard(scenario(checks=[run(), run("workflow-lint", conclusion="failure", run_id=2)])),
                           "workflow-lint")

    def test_a_missing_required_check_is_refused(self):
        self.assertRefused(self.guard(scenario(checks=[run("workflow-lint")])), "check on the head is none")

    def test_a_required_check_from_another_app_is_refused(self):
        self.assertRefused(self.guard(scenario(checks=[run(app=999)])), "check on the head is none")

    def test_a_neutral_required_check_is_refused(self):
        self.assertRefused(self.guard(scenario(checks=[run(conclusion="neutral")])), "not completed success")

    def test_neutral_and_skipped_other_checks_merge(self):
        checks = [run(), run("lint", conclusion="neutral", run_id=2), run("docs", conclusion="skipped", run_id=3)]
        self.assertMerged(self.guard(scenario(checks=checks)))

    def test_an_older_failed_run_of_a_green_rerun_is_ignored(self):
        self.assertMerged(self.guard(scenario(checks=[run(conclusion="failure", run_id=1), run(run_id=2)])))

    def test_a_newer_failed_rerun_is_refused(self):
        self.assertRefused(self.guard(scenario(checks=[run(run_id=1), run(conclusion="failure", run_id=2)])),
                           "not completed green")

    def test_paginated_checks_are_all_read(self):
        routes = scenario()
        routes[f"{API}/commits/{HEAD}/check-runs?per_page=100"] = [[
            {"check_runs": [run()]}, {"check_runs": [run("e2e", conclusion="failure", run_id=5)]}]]
        self.assertRefused(self.guard(routes), "e2e")


class ReviewStatusTests(GuardTestCase):
    def test_a_missing_agent_review_is_refused(self):
        self.assertRefused(self.guard(scenario(statuses=[])), "agent-review status on the head is missing")

    def test_a_failed_or_pending_agent_review_is_refused(self):
        for state in ("failure", "pending", "error"):
            self.assertRefused(self.guard(scenario(statuses=[review(state=state)])), f"is {state}, not success")

    def test_another_context_does_not_count(self):
        self.assertRefused(self.guard(scenario(statuses=[review(context="agent-review-x")])), "missing")

    def test_a_status_on_a_different_head_does_not_count(self):
        routes = scenario(statuses=[])
        routes[f"{API}/commits/{OTHER}/status?per_page=100"] = [{"statuses": [review()]}]
        code, out, err, fake = result = self.guard(routes)
        self.assertRefused(result, "missing")
        self.assertIn(f"{API}/commits/{HEAD}/status?per_page=100", [FakeGh.key(c) for c in fake.calls])
        self.assertNotIn(f"{API}/commits/{OTHER}/status?per_page=100", [FakeGh.key(c) for c in fake.calls])

    def test_the_newest_agent_review_wins(self):
        statuses = [review(status_id=2, state="failure"), review(status_id=1)]
        self.assertRefused(self.guard(scenario(statuses=statuses)), "is failure")
        statuses = [review(status_id=1, state="failure"), review(status_id=2)]
        self.assertMerged(self.guard(scenario(statuses=statuses)))

    def test_a_status_without_a_description_is_refused(self):
        self.assertRefused(self.guard(scenario(statuses=[review(description="")])), "no description")

    def test_a_status_without_a_tier_is_refused(self):
        for description in ("reviewer=a/b", "tier=3 reviewer=a/b", "tier=x reviewer=a/b", "tier=12 reviewer=a/b",
                            "tier=1 tier=2 reviewer=a/b", "subtier=2 reviewer=a/b"):
            self.assertRefused(self.guard(scenario(statuses=[review(description=description)])), "tier=0")

    def test_a_status_without_a_reviewer_is_refused(self):
        for description in ("tier=2", "tier=2 reviewer=", "tier=2 reviewer=openai", "tier=2 by openai/gpt-5"):
            self.assertRefused(self.guard(scenario(statuses=[review(description=description)])),
                               "reviewer=<vendor>/<model>")

    def test_the_description_is_read_without_case(self):
        self.assertMerged(self.guard(scenario(statuses=[review(description="Tier=2 Reviewer=OpenAI/GPT-5 verdict=pass")])))


class TierFloorTests(GuardTestCase):
    def below(self, files, tier: int, floor: int):
        status = review(description=f"tier={tier} reviewer=openai/gpt-5")
        self.assertRefused(self.guard(scenario(files=files, statuses=[status])), f"below the computed floor {floor}")

    def at(self, files, tier: int):
        status = review(description=f"tier={tier} reviewer=openai/gpt-5")
        self.assertMerged(self.guard(scenario(files=files, statuses=[status])))

    def test_a_sensitive_path_is_tier_two(self):
        self.below([changed("tools/check.py")], 1, 2)
        self.below([changed("docs/AGENTS.md")], 1, 2)
        self.at([changed("tools/check.py")], 2)

    def test_a_rename_is_tier_two(self):
        self.below([changed("docs/new.md", 0, 0, "renamed", "docs/old.md")], 1, 2)

    def test_a_rename_out_of_a_sensitive_path_is_tier_two(self):
        self.below([changed("docs/x.md", 1, 0, "renamed", "agents/x.md")], 1, 2)

    def test_a_copy_from_a_non_markdown_file_is_tier_one(self):
        self.below([changed("docs/x.md", 1, 0, "copied", "src/x.py")], 0, 1)

    def test_a_deletion_is_tier_two(self):
        self.below([changed("docs/old.md", 0, 3, "removed")], 1, 2)

    def test_more_than_three_hundred_lines_is_tier_two(self):
        self.below([changed("docs/a.md", 200), changed("docs/b.md", 50, 51)], 1, 2)
        self.at([changed("docs/a.md", 200), changed("docs/b.md", 50, 50)], 1)

    def test_more_than_fifty_lines_is_tier_one(self):
        self.below([changed("docs/a.md", 51)], 0, 1)
        self.at([changed("docs/a.md", 50)], 0)

    def test_a_non_markdown_file_is_tier_one(self):
        self.below([changed("src/app.py")], 0, 1)
        self.at([changed("src/app.py")], 1)

    def test_an_unknown_file_status_is_refused(self):
        self.assertRefused(self.guard(scenario(files=[changed(status="mystery")])), "cannot judge")

    def test_the_floor_is_review_tier_compute_tier(self):
        files = [changed("docs/a.md", 3), changed("x.py", 1, 0, "copied", ".github/workflows/check.yml")]
        floor = merge_guarded.tier_floor(files, SENSITIVE)
        self.assertEqual(floor["tier"], 2)
        self.assertEqual(floor["sensitive"], [".github/workflows/check.yml"])


class ReadFailureTests(GuardTestCase):
    def failing(self, key: str, needle: str):
        routes = scenario()
        routes[key] = [{"__status__": 1, "__stderr__": "gh: Server Error (HTTP 502)\n"}]
        code, out, err, fake = self.guard(routes, reviewed=["README.md"])
        self.assertEqual(code, 1, err)
        self.assertIn(needle, err)
        self.assertEqual(fake.writes, [])

    def test_a_failed_repo_view_exits_1(self):
        self.failing("repo view", "cannot read the repository")

    def test_a_failed_pr_read_exits_1(self):
        self.failing(f"{API}/pulls/7", "cannot read PR #7")

    def test_a_failed_file_read_exits_1(self):
        self.failing(f"{API}/pulls/7/files?per_page=100", "cannot read the PR files")

    def test_a_failed_check_read_exits_1(self):
        self.failing(f"{API}/commits/{HEAD}/check-runs?per_page=100", "cannot read the check runs")

    def test_a_failed_status_read_exits_1(self):
        self.failing(f"{API}/commits/{HEAD}/status?per_page=100", "cannot read the commit statuses")

    def test_unparseable_output_exits_1(self):
        routes = scenario()
        routes[f"{API}/pulls/7"] = [{"__raw__": "not json"}]
        code, out, err, fake = self.guard(routes)
        self.assertEqual(code, 1, err)
        self.assertEqual(fake.writes, [])


class MergeTests(GuardTestCase):
    def test_a_merge_github_declines_exits_2(self):
        self.assertExit(self.guard(scenario(merge={"merged": False, "message": "Head branch was modified"})), 2,
                        "GitHub did not merge: Head branch was modified", merged=True)

    def test_a_failed_merge_call_exits_1(self):
        routes = scenario()
        routes[f"{API}/pulls/7/merge"] = [{"__status__": 1, "__stderr__": "gh: Conflict (HTTP 409)\n"}]
        self.assertExit(self.guard(routes), 1, "the merge call failed", merged=True)

    def test_an_unparseable_merge_response_exits_1(self):
        for body in ({"__raw__": "oops"}, {"__raw__": "[]"}, {"merged": "yes"}):
            routes = scenario()
            routes[f"{API}/pulls/7/merge"] = [body]
            self.assertExit(self.guard(routes), 1, "cannot parse the merge response", merged=True)


class PostMergeTests(GuardTestCase):
    def test_a_merge_response_without_a_sha_exits_3(self):
        self.assertExit(self.guard(scenario(merge={"merged": True})), 3, "no merge commit sha", merged=True)

    def test_a_one_parent_merge_exits_3(self):
        self.assertExit(self.guard(scenario(commit={"parents": [{"sha": HEAD}]})), 3, "1 parents, not 2", merged=True)

    def test_a_second_parent_that_is_not_the_head_exits_3(self):
        commit = {"parents": [{"sha": HEAD}, {"sha": OTHER}]}
        self.assertExit(self.guard(scenario(commit=commit)), 3, "second parent", merged=True)

    def test_an_unreadable_merge_commit_exits_3(self):
        routes = scenario()
        routes[f"{API}/commits/{MERGE}"] = [{"__status__": 1, "__stderr__": "gh: Server Error (HTTP 500)\n"}]
        self.assertExit(self.guard(routes), 3, "cannot read the merge commit", merged=True)

    def test_a_branch_left_behind_exits_3(self):
        self.assertExit(self.guard(scenario(branch=[{"ref": f"refs/heads/{BRANCH}"}])), 3, "still exists", merged=True)

    def test_a_slow_branch_deletion_is_polled(self):
        code, out, err, fake = result = self.guard(scenario(branch=[{"ref": "x"}, NOT_FOUND]))
        self.assertMerged(result)
        self.assertEqual(fake.counts[f"{API}/git/ref/heads/{BRANCH}"], 2)

    def test_an_unreadable_branch_ref_exits_3(self):
        for stderr in ("gh: Server Error (HTTP 500)\n", "gh: Not Found (HTTP 404) \n", "error: gh: Not Found (HTTP 404)\n"):
            self.assertExit(self.guard(scenario(branch=[{"__status__": 1, "__stderr__": stderr}])), 3,
                            "cannot verify the branch was deleted", merged=True)

    def test_a_branch_name_is_encoded_in_the_ref_url(self):
        pr = pull_request(head={"sha": HEAD, "ref": "fix/100%#1?", "repo": {"full_name": REPO}})
        routes = scenario(prs=[pr])
        routes[f"{API}/git/ref/heads/fix/100%25%231%3F"] = [NOT_FOUND]
        self.assertMerged(self.guard(routes))

    def test_failed_default_branch_ci_exits_3(self):
        self.assertExit(self.guard(scenario(main_checks=[run(conclusion="failure")])), 3, "completed failure", merged=True)

    def test_default_branch_ci_from_another_app_does_not_count(self):
        self.assertExit(self.guard(scenario(main_checks=[run(app=999)])), 3, "did not finish green", merged=True)

    def test_default_branch_ci_that_never_finishes_exits_3(self):
        self.assertExit(self.guard(scenario(main_checks=[run(status="queued", conclusion=None)])), 3,
                        "did not finish green", merged=True)

    def test_default_branch_ci_is_polled_until_green(self):
        routes = scenario()
        routes[f"{API}/commits/{MERGE}/check-runs?per_page=100"] = [
            [{"check_runs": [run(status="in_progress", conclusion=None)]}], [{"check_runs": [run(run_id=2)]}]]
        self.assertMerged(self.guard(routes))

    def test_an_unreadable_default_branch_ci_exits_3(self):
        routes = scenario()
        routes[f"{API}/commits/{MERGE}/check-runs?per_page=100"] = [{"__status__": 1, "__stderr__": "boom\n"}]
        self.assertExit(self.guard(routes), 3, "cannot read the default branch CI", merged=True)


class ParsingTests(unittest.TestCase):
    def test_json_values_reads_concatenated_pages(self):
        self.assertEqual(merge_guarded.json_values('[1][2]\n{"a": 1}'), [[1], [2], {"a": 1}])
        self.assertEqual(merge_guarded.json_values(""), [])

    def test_the_required_check_is_the_shipped_job(self):
        workflow = ROOT / ".github" / "workflows" / "check.yml"
        if workflow.is_file():
            self.assertRegex(workflow.read_text(encoding="utf-8"), rf"(?m)^  {merge_guarded.REQUIRED_CHECK}:$")


if __name__ == "__main__":
    unittest.main()
