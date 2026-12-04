"""Tests for tools/merge_guarded.py. Standard library only.

In this repository the file lives in root-level `tool-tests/`; the root suite copies it into a generated
project that has the `github` module, as `tools/tests/`, and runs it there. Every test drives the guard
with a fake `gh` (the guard's one call wrapper), so no test reaches GitHub and none can merge anything.
"""
from __future__ import annotations

import base64
import hashlib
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
ANS = ".copier-answers.yml"
NOT_FOUND = {"__status__": 1, "__stderr__": "gh: Not Found (HTTP 404)\n"}
WRITE_FLAGS = ("-X", "--method", "-f", "-F", "--field", "--raw-field", "--input")


def blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def self_files() -> dict[str, bytes]:
    """The guard's own three files as this process loaded them: the default branch must hold the same bytes."""
    return {rel: path.read_bytes() for rel, path in merge_guarded.loaded_self_files().items()}


def default_files(policy: str = "agent") -> dict:
    """The default branch's files the guard reads: path -> text, bytes, or (mode, bytes)."""
    return {".copier-answers.yml": ANSWERS.format(policy=policy), "agents/sensitive-paths.txt": SENSITIVE,
            **self_files()}


def tree_routes(files: dict) -> dict[str, list]:
    """Fake `git/trees` and `git/blobs` routes for a commit holding `files`; the root tree is DEFAULT_SHA.
    A value is text, bytes or (mode, bytes); None leaves the path out."""
    root: dict = {}
    for path, value in files.items():
        if value is None:
            continue
        mode, data = value if isinstance(value, tuple) else ("100644", value)
        data = data.encode("utf-8") if isinstance(data, str) else data
        node = root
        *dirs, name = path.split("/")
        for d in dirs:
            node = node.setdefault(d, {})
        node[name] = (mode, data)
    routes: dict[str, list] = {}

    def build(prefix: str, node: dict) -> str:
        entries = []
        for name, child in sorted(node.items()):
            if isinstance(child, dict):
                entries.append({"path": name, "mode": "040000", "type": "tree", "sha": build(prefix + name + "/", child)})
            else:
                mode, data = child
                sha = blob_sha(data)
                entries.append({"path": name, "mode": mode, "type": "commit" if mode == "160000" else "blob", "sha": sha})
                routes[f"{API}/git/blobs/{sha}"] = [{"sha": sha, "encoding": "base64",
                                                      "content": base64.encodebytes(data).decode("ascii")}]
        sha = DEFAULT_SHA if not prefix else hashlib.sha1(prefix.encode()).hexdigest()
        routes[f"{API}/git/trees/{sha}"] = [{"sha": sha, "tree": entries, "truncated": False}]
        return sha

    build("", root)
    return routes


def pull_request(**over) -> dict:
    value = {"number": 7, "state": "open", "draft": False, "title": "Add the widget",
             "base": {"ref": "main", "sha": DEFAULT_SHA, "repo": {"full_name": REPO}},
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


def scenario(*, policy: str = "agent", prs=None, recheck_pr=None, recheck_prs=None, after_pr=None, files=None, checks=None,
             statuses=None, merge=None, commit=None, main_checks=None, branch=None, trusted: dict | None = None,
             default_ref=None, recheck_ref=None, settings=None, default_branch: str = "main") -> dict[str, list]:
    """Fake GitHub. `pulls/7` answers the polls (`prs`), then the re-read right before the merge (`recheck_pr`,
    default the last poll), then the read after the merge (`after_pr`). Each PR gets `changed_files` from `files`
    unless it sets its own."""
    files = files if files is not None else [changed()]
    count = len({f["filename"] for f in files if isinstance(f, dict) and "filename" in f})

    def counted(pr):
        return {"changed_files": count, **pr} if isinstance(pr, dict) else pr

    polls = [counted(pr) for pr in (prs if prs is not None else [pull_request()])]
    merged_pr = after_pr if after_pr is not None else pull_request(state="closed", merged=True, merge_commit_sha=MERGE)
    ref = default_ref if default_ref is not None else {
        "ref": f"refs/heads/{default_branch}", "object": {"sha": DEFAULT_SHA, "type": "commit"}}
    return {
        "repo view": [{"nameWithOwner": REPO, "defaultBranchRef": {"name": default_branch}}],
        API: [settings if settings is not None else {"full_name": REPO, "delete_branch_on_merge": True}],
        f"{API}/pulls/7": polls + [counted(pr) for pr in (recheck_prs if recheck_prs is not None else
                                                          [recheck_pr if recheck_pr is not None else polls[-1]])]
                          + [counted(merged_pr)],
        f"{API}/pulls/7/files?per_page=100": [[files]],
        f"{API}/git/ref/heads/{default_branch}": [ref, recheck_ref if recheck_ref is not None else ref],
        **tree_routes({**default_files(policy), **(trusted or {})}),
        f"{API}/commits/{HEAD}/check-runs?per_page=100": [[{"total_count": 1, "check_runs": checks or [run()]}]],
        f"{API}/commits/{HEAD}/statuses?per_page=100": [[statuses if statuses is not None else [review()]]],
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
              env: dict | None = None, granted: bool = False):
        routes = routes if routes is not None else scenario()
        if args is None:
            names = reviewed if reviewed is not None else [
                f["filename"] for f in routes[f"{API}/pulls/7/files?per_page=100"][0][0]]
            listing = self.tmp / "reviewed-files.txt"
            listing.write_text("".join(f"{n}\n" for n in sorted(names)), encoding="utf-8")
            args = (["--owner-granted"] if granted else []) + ["7", HEAD, str(listing)]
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
        code, out, err, fake = result = self.guard(scenario(policy="owner"), granted=True)
        call = self.assertMerged(result)
        self.assertIn("cannot verify the owner's grant", out)
        self.assertTrue(next(a for a in call if a.startswith("commit_message=")).endswith("merge_policy=owner"))

    def test_the_repository_comes_from_gh_repo_view(self):
        code, out, err, fake = result = self.guard()
        self.assertMerged(result)
        self.assertEqual(fake.calls[0], ["repo", "view", "--json", "nameWithOwner,defaultBranchRef"])
        self.assertTrue(all(FakeGh.key(c).startswith(API) for c in fake.calls[1:]), fake.calls)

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
        routes = scenario(default_branch="trunk", prs=[pull_request(base={"ref": "trunk"})])
        self.assertRefused(self.guard(routes), "the default branch is trunk")

    def test_a_moved_head_is_refused(self):
        pr = pull_request(head={"sha": OTHER, "ref": BRANCH, "repo": {"full_name": REPO}})
        self.assertRefused(self.guard(scenario(prs=[pr])), f"not the reviewed {HEAD}")

    def test_mergeable_state_is_polled_until_clean(self):
        code, out, err, fake = result = self.guard(scenario(prs=[pull_request(mergeable_state="unknown"),
                                                                 pull_request(mergeable_state="clean")]))
        self.assertMerged(result)
        self.assertEqual(fake.counts[f"{API}/pulls/7"], 4)  # two polls, the re-read before the merge, the read after

    def test_mergeable_state_that_stays_unknown_is_refused(self):
        self.assertRefused(self.guard(scenario(prs=[pull_request(mergeable_state=None)] * 2)), "mergeable_state is null")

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

    def test_the_documented_manifest_format_is_what_the_guard_reads(self):
        # Odd names are written literally, one per line with a line feed, a rename by its new path only.
        odd = ['Print "Hello".md', "back\\slash.md", "tab\there.md", "caf\u00e9.md", "sp ace.md"]
        files = [changed(n) for n in odd] + [changed("new.md", 0, 0, "renamed", "old.md")]
        listing = self.tmp / "r.txt"
        listing.write_bytes(("".join(f"{n}\n" for n in odd) + "new.md\n").encode("utf-8"))
        self.assertMerged(self.guard(scenario(files=files), args=["7", HEAD, str(listing)]))

    def test_a_missing_final_line_feed_is_read(self):
        # The writer terminates every path with a line feed; the reader also takes an unterminated last path.
        files = [changed("a.md"), changed("b.md")]
        listing = self.tmp / "r.txt"
        listing.write_bytes(b"a.md\nb.md")
        self.assertMerged(self.guard(scenario(files=files), args=["7", HEAD, str(listing)]))

    def test_a_manifest_that_departs_from_the_documented_format_is_refused(self):
        files = [changed("a.md"), changed("b.md"), changed("new.md", 0, 0, "renamed", "old.md")]
        shapes = {
            "carriage returns": b"a.md\r\nb.md\r\nnew.md\r\n",
            "a blank line": b"a.md\n\nb.md\nnew.md\n",
            "a duplicate": b"a.md\na.md\nb.md\nnew.md\n",
            "the previous path of a rename": b"a.md\nb.md\nnew.md\nold.md\n",
            "a missing path": b"a.md\nb.md\n",
            "quoted names": b'"a.md"\nb.md\nnew.md\n',
        }
        for name, content in shapes.items():
            with self.subTest(name):
                listing = self.tmp / "r.txt"
                listing.write_bytes(content)
                self.assertRefused(self.guard(scenario(files=files), args=["7", HEAD, str(listing)]),
                                   "differs from the reviewed list")

    def test_a_manifest_that_is_not_utf8_is_refused(self):
        listing = self.tmp / "r.txt"
        listing.write_bytes(b"README.md\n\xff\xfe\n")
        self.assertRefused(self.guard(args=["7", HEAD, str(listing)]), "as UTF-8")

    def test_a_pr_at_the_file_list_cap_is_refused(self):
        files = [changed(f"docs/{i:04}.md") for i in range(3000)]
        self.assertRefused(self.guard(scenario(files=files)), "3000 or more files")

    def test_a_file_name_with_a_line_break_is_refused(self):
        for name in ("docs/a\nb.md", "docs/a\rb.md"):
            self.assertRefused(self.guard(scenario(files=[changed(name)]), reviewed=["x"]), "newline or carriage return")

    def test_an_old_path_with_a_line_break_is_refused(self):
        for previous in ("tools/a\nb.py", "x.py\n", "a\rb.md"):
            with self.subTest(previous=previous):
                self.assertRefused(self.guard(scenario(files=[changed("docs/new.md", 1, 0, "renamed", previous)])),
                                   "old path, contains a newline or carriage return")

    def test_paginated_files_are_all_read(self):
        routes = scenario(files=[changed("a.md"), changed("b.md")])
        routes[f"{API}/pulls/7/files?per_page=100"] = [[[changed("a.md")], [changed("b.md")]]]
        self.assertMerged(self.guard(routes, reviewed=["a.md", "b.md"]))

    def test_a_list_shorter_than_changed_files_is_refused(self):
        routes = scenario(prs=[pull_request(changed_files=2)])
        self.assertRefused(self.guard(routes), "GitHub listed 1 distinct changed files, but the PR says it changes 2")

    def test_a_duplicated_path_does_not_count_twice(self):
        routes = scenario(files=[changed("a.md"), changed("a.md")], prs=[pull_request(changed_files=2)])
        self.assertRefused(self.guard(routes), "listed 1 distinct changed files")

    def test_a_file_read_with_no_page_exits_1(self):
        routes = scenario()
        routes[f"{API}/pulls/7/files?per_page=100"] = [[]]
        code, out, err, fake = self.guard(routes, reviewed=[])
        self.assertEqual((code, fake.writes), (1, []), err)
        self.assertIn("no page came back", err)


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
        keys = [FakeGh.key(c) for c in fake.calls]
        trees = [k for k in keys if "/git/trees/" in k]
        self.assertEqual(trees[0], f"{API}/git/trees/{DEFAULT_SHA}", trees)
        self.assertFalse(any("/contents/" in k for k in keys), keys)
        self.assertFalse(any(HEAD in k for k in keys if "/git/" in k), keys)

    def test_the_trusted_tier_floor_ignores_a_weakened_list_in_the_pr(self):
        # The PR empties the sensitive list; the floor still comes from the default branch, so tier=1 is too low.
        files = [changed("agents/sensitive-paths.txt", 0, 40)]
        self.assertRefused(self.guard(scenario(files=files, statuses=[review(description="tier=1 reviewer=a/b")])),
                           "below the computed floor 2")

    def test_a_missing_answers_file_is_refused(self):
        self.assertRefused(self.guard(scenario(trusted={ANS: None})), "merge policy is unknown")

    def test_an_invalid_policy_is_refused(self):
        bad = ("merge_policy: anyone\n", "merge_policy:\n", "project_name: x\n", "  merge_policy: agent\n",
               "merge_policy: agent\nmerge_policy: owner\n", "merge_policy: agent # comment\n",
               "merge_policy: Agent\n", "merge_policy:agent\n", "merge_policy:  agent\n",
               "merge_policy: agent\n\"merge_policy\": owner\n", "merge_policy: agent\n'merge_policy': owner\n",
               "merge_policy: agent\n? merge_policy\n: owner\n", "merge_policy : owner\n",
               "merge_policy: 'agent\n", "merge_policy: \"agent'\n", "? merge_policy\n: agent\n")
        for text in bad:
            with self.subTest(text=text):
                self.assertRefused(self.guard(scenario(trusted={ANS: text})), ".copier-answers.yml")

    def test_a_value_or_an_indented_line_may_mention_the_key(self):
        for text in ("description: Documents merge_policy settings\nmerge_policy: agent\n",
                     "description: |\n  Our merge_policy: owner, explained.\n  merge_policy: owner\nmerge_policy: agent\n",
                     "merge_policy: agent\nnote: merge_policy is agent\n"):
            with self.subTest(text=text):
                code, out, err, fake = result = self.guard(scenario(trusted={ANS: text}))
                self.assertMerged(result)
                self.assertIn("merge_policy=agent", out)

    def test_a_policy_value_that_continues_is_refused(self):
        for text in ("merge_policy: agent\n  only\n", "merge_policy: agent\n  merge_policy: owner\n",
                     "merge_policy: agent\n\n\t# note\n", "merge_policy: agent\n\n   owner\nprofile: full\n"):
            with self.subTest(text=text):
                self.assertRefused(self.guard(scenario(trusted={ANS: text})), "continues on an indented line")

    def test_unsupported_top_level_forms_are_refused(self):
        for text in ("---\nmerge_policy: agent\n", "merge_policy: agent\n...\n", "%YAML 1.2\nmerge_policy: agent\n",
                     "merge_policy: agent\n{merge_policy: owner}\n", "merge_policy: agent\n[x]\n"):
            with self.subTest(text=text):
                self.assertRefused(self.guard(scenario(trusted={ANS: text})), "does not read")

    def test_unsupported_top_level_key_forms_are_refused(self):
        for text in ("merge_policy: agent\n!!str merge_policy: owner\n", "merge_policy: agent\n!x merge_policy: owner\n",
                     '"merge\\u005fpolicy": owner\nmerge_policy: agent\n', '"merge\\x5fpolicy": owner\nmerge_policy: agent\n',
                     "merge_policy: agent\n'merge''policy': owner\n", "&a merge_policy: agent\n",
                     "merge_policy: agent\n*a : owner\n", "merge_policy: agent\n<<: *base\n", '"merge_policy: agent\n'):
            with self.subTest(text=text):
                self.assertRefused(self.guard(scenario(trusted={ANS: text})), ".copier-answers.yml")

    def test_yaml_only_line_breaks_are_refused(self):
        for text in ("merge_policy: agent\ndescription: a\x85merge_policy: owner\n",
                     "merge_policy: agent\ndescription: a\u2028merge_policy: owner\n",
                     "description: a\u2029b\nmerge_policy: agent\n"):
            with self.subTest(text=text):
                self.assertRefused(self.guard(scenario(trusted={ANS: text})), "which YAML reads as a line break")

    def test_a_byte_order_mark_is_refused(self):
        # The parser refuses any BOM rather than strip one: a BOM before a key hides it from the key check.
        for text in ("\ufeffmerge_policy: owner\nmerge_policy: agent\n", "\ufeffmerge_policy: agent\n",
                     "merge_policy: agent\n\ufeffmerge_policy: owner\n"):
            with self.subTest(text=text):
                self.assertRefused(self.guard(scenario(trusted={ANS: text})), "byte-order mark")

    def test_the_merge_policy_check_copies_this_grammar_verbatim(self):
        # The GitHub reference's merge-policy check picks the merge route with a copy of this parser, so a
        # project without the guard reads the policy the same way. Change both together.
        import ast
        reference = ROOT / "agents" / "skills" / "merge-work" / "references" / "github.md"
        if not reference.is_file():
            self.skipTest("this project has no merge-work GitHub reference")
        text = reference.read_text(encoding="utf-8")
        block = text.split("# merge-policy check:", 1)[1].split("<<'PY'", 1)[1].split("\n", 1)[1].split("\nPY\n", 1)[0]
        names = ("ANSWERS_FILE", "POLICY_LINE", "KEY_LINE", "YAML_ONLY_BREAKS", "UNSUPPORTED_TOP_LEVEL",
                 "parse_merge_policy")

        def grammar(tree):
            found = {}
            for node in tree.body:
                if isinstance(node, ast.FunctionDef) and node.name in names:
                    found[node.name] = ast.dump(node)
                elif (isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
                      and node.targets[0].id in names):
                    found[node.targets[0].id] = ast.dump(node)
            return found
        shipped = grammar(ast.parse(Path(merge_guarded.__file__).read_text(encoding="utf-8")))
        self.assertEqual(sorted(shipped), sorted(names))
        self.assertEqual(grammar(ast.parse(block)), shipped)

    def test_the_helps_manifest_command_is_the_one_the_reviewers_block_runs(self):
        # The help describes the manifest on its own (see test_the_help_stands_alone); the reviewer's block in
        # review-tiers.md must write the format the help describes, from the same git command.
        tiers = ROOT / "agents" / "skills" / "orchestrate-work" / "references" / "review-tiers.md"
        if not tiers.is_file():
            self.skipTest("this project has no review-tiers reference")
        code, out, err, fake = self.guard(args=["--help"])
        self.assertEqual(code, 0, err)
        self.assertIn("`git diff --name-only -z <base>...<head>`", out)
        self.assertNotIn("pulls/", out)
        self.assertNotIn("| sort >", out)
        text = tiers.read_text(encoding="utf-8")
        self.assertIn("# reviewed-files manifest:", text)
        block = text.split("# reviewed-files manifest:", 1)[1].split("\n```\n", 1)[0]
        self.assertIn('"git", "diff", "--name-only", "-z"', block)
        self.assertNotIn("/files", block, "the manifest is never made from the pull request's live file list")

    def test_the_help_stands_alone(self):
        # The help describes the manifest, the trusted checkout and the pinned write itself, claims no authority and
        # points to no other file's instructions.
        code, out, err, fake = self.guard(args=["--help"])
        self.assertEqual(code, 0, err)
        self.assertIn("`git diff --name-only -z <base>...<head>`", out)  # one line, so it can be copied
        out = " ".join(out.split())  # the help wraps lines: compare the words, not the line breaks
        for text in ("reviewed-files manifest", "one repository-relative path per line", "any order",
                     "no blank lines, no duplicates, no carriage returns", "listed by its new path only",
                     "git diff --name-only -z <base>...<head>", "split on NUL and write each",
                     "Never make it from the pull request's live file list", "not valid UTF-8",
                     "write each name followed by a line feed (`\\n`)", "also accepts a last path with no final line feed",
                     "it does not detect a change of the default branch during its own run",
                     "(also when GitHub answers `merged: false`)", "After 3 read the PR before doing anything else",
                     "the outcome is uncertain or incomplete", "may each be quoted with single or double quotes",
                     "python3 -I -B tools/merge_guarded.py", "clean, trusted checkout",
                     "Running the guard grants no authority", "only records a grant the caller already",
                     "merge commit pinned to the head"):
            self.assertIn(text, out)
        for text in ("references/", "recipe", "SKILL.md", "orchestrator merges", "pulls/", "| sort >"):
            self.assertNotIn(text, out)

    def test_quoted_canonical_keys_and_the_copier_output_are_accepted(self):
        for text in ('"merge_policy": agent\n', "'merge_policy': 'agent'\n", '"project_name": x\nmerge_policy: agent\n'):
            with self.subTest(text=text):
                self.assertMerged(self.guard(scenario(trusted={ANS: text})))
        answers = ROOT / ".copier-answers.yml"
        if answers.is_file():
            self.assertIn(merge_guarded.parse_merge_policy(answers.read_text(encoding="utf-8")), ("agent", "owner"))

    def test_nested_keys_under_other_mappings_are_accepted(self):
        for text in ("settings:\n  merge_policy: owner\nmerge_policy: agent\n",
                     "merge_policy: agent\nsettings:\n  merge_policy: owner\n",
                     "merge_policy: agent\ncustom_modules:\n- evals\n"):
            with self.subTest(text=text):
                code, out, err, fake = result = self.guard(scenario(trusted={ANS: text}))
                self.assertMerged(result)
                self.assertIn("merge_policy=agent", out)

    def test_a_quoted_policy_is_accepted(self):
        for text in ("merge_policy: 'agent'\n", 'merge_policy: "agent"\n', "merge_policy: agent  \n"):
            self.assertMerged(self.guard(scenario(trusted={ANS: "_commit: v1\n" + text})))

    def test_a_symlink_is_refused_even_when_the_contents_api_says_file(self):
        # GitHub's contents API reports a symlink to a regular file as type=file; the git tree says mode 120000.
        routes = scenario(trusted={ANS: ("120000", b"merge_policy: agent\n")})
        routes[f"{API}/contents/.copier-answers.yml?ref={DEFAULT_SHA}"] = [
            {"type": "file", "path": ".copier-answers.yml", "encoding": "base64",
             "content": base64.encodebytes(b"merge_policy: agent\n").decode("ascii")}]
        code, out, err, fake = result = self.guard(routes)
        self.assertRefused(result, ".copier-answers.yml on the default branch is not a regular file (mode 120000)")
        self.assertFalse(any("/contents/" in FakeGh.key(c) for c in fake.calls))

    def test_a_trusted_path_that_is_not_a_regular_file_is_refused(self):
        for trusted, needle in (({ANS: None, ".copier-answers.yml/x": "y"}, "mode 040000"),
                                ({ANS: ("160000", b"sub")}, "mode 160000"),
                                ({"agents/sensitive-paths.txt": ("120000", b"tools/\n")}, "mode 120000"),
                                ({"agents/sensitive-paths.txt": None, "agents": ("120000", b"elsewhere")},
                                 "agents is mode 120000")):
            with self.subTest(needle=needle):
                self.assertRefused(self.guard(scenario(trusted=trusted)), needle)

    def test_a_directory_entry_with_another_mode_is_refused(self):
        routes = scenario()
        root = routes[f"{API}/git/trees/{DEFAULT_SHA}"][0]["tree"]
        next(e for e in root if e["path"] == "agents")["mode"] = "120000"
        self.assertRefused(self.guard(routes), "agents is mode 120000")

    def test_an_executable_trusted_file_is_a_regular_file(self):
        self.assertMerged(self.guard(scenario(trusted={ANS: ("100755", ANSWERS.format(policy="agent").encode())})))

    def test_a_blob_that_does_not_match_its_sha_is_refused(self):
        routes = scenario()
        blob = next(k for k in routes if k.startswith(f"{API}/git/blobs/")
                    and base64.b64decode(routes[k][0]["content"]) == ANSWERS.format(policy="agent").encode())
        routes[blob] = [{"encoding": "base64", "content": base64.encodebytes(b"merge_policy: owner\n").decode()}]
        self.assertRefused(self.guard(routes), "does not match its blob sha")

    def test_a_truncated_tree_is_refused(self):
        routes = scenario()
        routes[f"{API}/git/trees/{DEFAULT_SHA}"][0]["truncated"] = True
        self.assertRefused(self.guard(routes), "malformed or truncated")

    def test_an_empty_sensitive_list_is_refused(self):
        for text in ("", "# only a comment\n\n"):
            self.assertRefused(self.guard(scenario(trusted={"agents/sensitive-paths.txt": text})), "is empty")

    def test_a_missing_sensitive_list_is_refused(self):
        self.assertRefused(self.guard(scenario(trusted={"agents/sensitive-paths.txt": None})), "no sensitive-path list")

    def test_a_pattern_holding_the_bash_placeholder_is_refused(self):
        # The template repository's bash guard reads `__DOUBLESTAR__` as `**`; its floor could be higher than ours.
        for pattern in ("glob/*__DOUBLESTAR__.md", "lit/__DOUBLESTAR__.md"):
            with self.subTest(pattern=pattern):
                routes = scenario(trusted={"agents/sensitive-paths.txt": SENSITIVE + pattern + "\n"})
                self.assertRefused(self.guard(routes), "reserved text __DOUBLESTAR__")
                self.assertIn("write `**` to cross directories", self.guard(routes)[2])

    def test_a_list_with_unusual_whitespace_is_refused(self):
        # str.strip() and str.splitlines() treat these as space or a line break; a plain shell reader does not, so
        # the patterns would differ between readers. Spaces, tabs and CRLF line ends read the same everywhere.
        for text, needle in (("\u00a0tools/\n", "U+00A0"), ("tools/\u00a0\n", "U+00A0"), ("a\x0bb/\n", "U+000B"),
                             ("a\x0cb/\n", "U+000C"), ("a\rb/\n", "U+000D"), ("a\u2028b/\n", "U+2028"),
                             ("a\x85b/\n", "U+0085"), ("a\x1cb/\n", "U+001C"), ("\ufefftools/\n", "U+FEFF"),
                             ("tools/\ndocs/\ufeffx\n", "U+FEFF")):
            with self.subTest(text=text):
                routes = scenario(trusted={"agents/sensitive-paths.txt": SENSITIVE + text})
                self.assertRefused(self.guard(routes), needle)
        routes = scenario(trusted={"agents/sensitive-paths.txt": "\ufeff" + SENSITIVE})
        self.assertRefused(self.guard(routes), "starts with a byte-order mark")

    def test_a_carriage_return_that_ends_the_file_is_accepted(self):
        # A CR before the end of the file ends the last line for every reader, as a CR before an LF does.
        routes = scenario(files=[changed("tools/check.py")], trusted={"agents/sensitive-paths.txt": "docs/\ntools/\r"},
                          statuses=[review(description="tier=1 reviewer=a/b")])
        self.assertRefused(self.guard(routes), "below the computed floor 2")
        self.assertIsNone(merge_guarded.sensitive_list_problem("docs/\ntools/\r"))
        self.assertIsNotNone(merge_guarded.sensitive_list_problem("docs/\rtools/\n"))

    def test_a_pattern_that_matches_the_empty_path_is_refused(self):
        # A file without an old path is tested as "" by one reader and not at all by another: `*` would split them.
        for extra in ("*\n", "**\n", "***\n", "docs/\n*\ntools/\n"):
            with self.subTest(extra=extra):
                routes = scenario(files=[changed("docs/note.md")], trusted={"agents/sensitive-paths.txt": SENSITIVE + extra},
                                  statuses=[review(description="tier=0 reviewer=a/b")])
                self.assertRefused(self.guard(routes), "matches the empty path")
        for fine in ("*.md\n", "*/\n", "**/\n", "docs/**\n"):
            with self.subTest(fine=fine):
                self.assertIsNone(merge_guarded.sensitive_list_problem(SENSITIVE + fine))

    def test_plain_spacing_comments_and_crlf_are_accepted(self):
        text = "# comment\r\n\r\n  tools/ \t\r\nagents/  # trailing comment\r\n\t\n./docs/\n"
        files = [changed("tools/check.py")]
        routes = scenario(files=files, trusted={"agents/sensitive-paths.txt": text},
                          statuses=[review(description="tier=1 reviewer=a/b")])
        self.assertRefused(self.guard(routes), "below the computed floor 2")
        self.assertMerged(self.guard(scenario(files=[changed("docs/a.md")], trusted={"agents/sensitive-paths.txt": text},
                                              statuses=[review(description="tier=0 reviewer=a/b")])))

    def test_a_github_sensitive_list_wins_as_in_review_tier(self):
        routes = scenario(files=[changed("docs/x.md")], statuses=[review(description="tier=0 reviewer=a/b")],
                          trusted={".github/sensitive-paths.txt": "docs/\n"})
        self.assertRefused(self.guard(routes), "below the computed floor 2")

    def test_a_failed_trusted_read_exits_1(self):
        failure = [{"__status__": 1, "__stderr__": "gh: Server Error (HTTP 500)\n"}]
        routes = scenario()
        routes[f"{API}/git/trees/{DEFAULT_SHA}"] = failure
        code, out, err, fake = self.guard(routes)
        self.assertEqual((code, fake.writes), (1, []), err)
        routes = scenario()
        for key in [k for k in routes if "/git/blobs/" in k]:
            routes[key] = failure
        code, out, err, fake = self.guard(routes)
        self.assertEqual((code, fake.writes), (1, []), err)
        self.assertIn("HTTP 500", err)

    def test_an_unresolvable_default_branch_exits_1(self):
        code, out, err, fake = self.guard(scenario(default_ref={"object": {"sha": "nope"}}))
        self.assertEqual(code, 1, err)
        self.assertEqual(fake.writes, [])


class SelfIntegrityTests(GuardTestCase):
    """The guard runs only as the default branch's code: a pull request cannot edit the guard that judges it."""

    def test_the_guard_compares_its_three_files_before_it_reads_the_pr(self):
        code, out, err, fake = result = self.guard()
        self.assertMerged(result)
        self.assertIn("guard source: consistent with the default branch", out)
        keys = [FakeGh.key(c) for c in fake.calls]
        before = keys[:keys.index(f"{API}/pulls/7")]
        self.assertEqual(sum("/git/blobs/" in k for k in before), len(merge_guarded.SELF_FILES), before)

    def test_a_changed_guard_file_is_refused(self):
        for rel in merge_guarded.SELF_FILES:
            with self.subTest(rel=rel):
                code, out, err, fake = result = self.guard(scenario(trusted={rel: self_files()[rel] + b"# edited\n"}))
                self.assertRefused(result, f"differs from {rel} on the default branch")
                self.assertNotIn(f"{API}/pulls/7", [FakeGh.key(c) for c in fake.calls])

    def test_a_guard_file_missing_on_the_default_branch_is_refused(self):
        for rel in merge_guarded.SELF_FILES:
            with self.subTest(rel=rel):
                self.assertRefused(self.guard(scenario(trusted={rel: None})), f"{rel} is not on the default branch")

    def test_a_guard_file_that_is_a_symlink_on_the_default_branch_is_refused(self):
        rel = "tools/review_tier.py"
        self.assertRefused(self.guard(scenario(trusted={rel: ("120000", self_files()[rel])})), "mode 120000")


class OwnerGrantTests(GuardTestCase):
    def test_owner_without_the_grant_flag_is_refused(self):
        self.assertRefused(self.guard(scenario(policy="owner")), "the trusted merge policy is owner")

    def test_the_grant_flag_under_agent_is_refused(self):
        self.assertRefused(self.guard(granted=True), "--owner-granted was given, but the trusted merge policy is agent")

    def test_the_policy_that_decides_is_the_trusted_one(self):
        # The PR (and this checkout) may say owner or agent; only the default branch's answer counts.
        files = [changed(".copier-answers.yml", 1, 1)]
        self.assertRefused(self.guard(scenario(policy="owner", files=files)), "the trusted merge policy is owner")
        self.assertMerged(self.guard(scenario(policy="owner", files=files), granted=True))


class SetupTests(GuardTestCase):
    def test_a_default_branch_without_push_ci_is_refused_before_anything_else(self):
        code, out, err, fake = result = self.guard(scenario(default_branch="trunk",
                                                            prs=[pull_request(base={"ref": "trunk"})]))
        self.assertRefused(result, "runs push CI only on main")
        self.assertEqual(len(fake.calls), 1, fake.calls)

    def test_a_repository_that_keeps_merged_branches_is_refused(self):
        self.assertRefused(self.guard(scenario(settings={"delete_branch_on_merge": False})),
                           "Automatically delete head branches")

    def test_hidden_branch_settings_fall_back_to_the_post_merge_check(self):
        self.assertMerged(self.guard(scenario(settings={"full_name": REPO})))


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
        routes[f"{API}/commits/{OTHER}/statuses?per_page=100"] = [[[review()]]]
        code, out, err, fake = result = self.guard(routes)
        self.assertRefused(result, "missing")
        self.assertIn(f"{API}/commits/{HEAD}/statuses?per_page=100", [FakeGh.key(c) for c in fake.calls])
        self.assertNotIn(f"{API}/commits/{OTHER}/statuses?per_page=100", [FakeGh.key(c) for c in fake.calls])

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

    def test_a_tier_field_must_match_whole(self):
        for description in ("tier=2pending reviewer=a/b", "tier=2, reviewer=a/b", "tier=2 reviewer=a/b,x/y,",
                            "xtier=2 reviewer=a/b", "tier=2 xreviewer=a/b"):
            with self.subTest(description=description):
                result = self.guard(scenario(statuses=[review(description=description)]))
                if description.startswith("tier=2 ") and "xreviewer" not in description:
                    self.assertMerged(result)
                else:
                    self.assertRefused(result, "tier=0" if "reviewer=a/b" in description.split() else "reviewer=")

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
        self.failing(f"{API}/commits/{HEAD}/statuses?per_page=100", "cannot read the commit statuses")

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

    def test_an_unparseable_merge_response_exits_3(self):
        # The merge call went through: whatever it answered, the merge may have happened, so never exit 1.
        for body in ({"__raw__": "oops"}, {"__raw__": "[]"}, {"merged": "yes"}, {"message": "no merged flag"}):
            routes = scenario()
            routes[f"{API}/pulls/7/merge"] = [body]
            self.assertExit(self.guard(routes), 3, "cannot parse the merge response", merged=True)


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


class ShapeTests(GuardTestCase):
    """Malformed evidence never passes by being skipped or defaulted: exit 1 before the merge call."""

    def assertUnparsed(self, routes, needle: str, **kwargs):
        code, out, err, fake = self.guard(routes, **kwargs)
        self.assertEqual(code, 1, f"{out}\n{err}")
        self.assertIn(needle, err)
        self.assertEqual(fake.writes, [])

    def test_a_draft_that_is_not_a_boolean_is_unparsed(self):
        for draft in (None, "false", 0):
            with self.subTest(draft=draft):
                self.assertUnparsed(scenario(prs=[pull_request(draft=draft)]), "boolean draft")

    def test_a_pr_without_a_head_object_is_unparsed(self):
        self.assertUnparsed(scenario(prs=[pull_request(head="feature/x")]), "cannot parse PR #7")

    def test_a_null_check_run_is_unparsed(self):
        routes = scenario()
        routes[f"{API}/commits/{HEAD}/check-runs?per_page=100"] = [[{"check_runs": [run(), None]}]]
        self.assertUnparsed(routes, "a check run is not an object")

    def test_a_check_run_without_an_app_or_id_is_unparsed(self):
        for broken in ({**run(), "app": None}, {k: v for k, v in run().items() if k != "id"}, {**run(), "name": 5}):
            routes = scenario()
            routes[f"{API}/commits/{HEAD}/check-runs?per_page=100"] = [[{"check_runs": [broken]}]]
            self.assertUnparsed(routes, "cannot parse the check runs")

    def test_a_check_run_page_without_a_list_is_unparsed(self):
        for page in ([run()], {"check_runs": None}, {}):
            routes = scenario()
            routes[f"{API}/commits/{HEAD}/check-runs?per_page=100"] = [[page]]
            self.assertUnparsed(routes, "cannot parse the check runs")

    def test_a_malformed_status_is_unparsed(self):
        for statuses in ([review(), None], [{"context": "agent-review", "state": "success"}]):
            self.assertUnparsed(scenario(statuses=statuses), "cannot parse the commit statuses")
        routes = scenario()
        for pages in ([{"state": "success"}], [[review()], None], []):
            routes = scenario()
            routes[f"{API}/commits/{HEAD}/statuses?per_page=100"] = [pages]
            self.assertUnparsed(routes, "the commit statuses")

    def test_a_rename_or_copy_without_a_previous_filename_is_unparsed(self):
        for status in ("renamed", "copied"):
            for previous in (None, ""):
                files = [changed("docs/new.md", 0, 0, status, previous)]
                self.assertUnparsed(scenario(files=files), f"is {status} but has no previous_filename")

    def test_a_malformed_file_record_is_unparsed(self):
        for item in (None, {"filename": "a.md", "status": "modified", "additions": 1},
                     {"filename": "a.md", "status": "modified", "additions": True, "deletions": 0}):
            routes = scenario()
            routes[f"{API}/pulls/7/files?per_page=100"] = [[[item]]]
            self.assertUnparsed(routes, "cannot parse the PR files", reviewed=["a.md"])
        routes = scenario()
        routes[f"{API}/pulls/7/files?per_page=100"] = [[{"filename": "a.md"}]]
        self.assertUnparsed(routes, "a page is not a list", reviewed=["a.md"])

    def test_an_unexpected_error_before_the_merge_exits_1(self):
        fake_calls = []

        def broken(args):
            fake_calls.append(args)
            raise TypeError("boom")

        code = Guard(gh=broken, sleep=lambda s: None, environ={}, out=io.StringIO(), err=io.StringIO()).run(
            ["7", HEAD, str(self._listing())])
        self.assertEqual(code, 1)

    def test_an_unexpected_error_after_the_merge_exits_3(self):
        routes = scenario()
        inner = FakeGh(routes)

        def flaky(args):
            if FakeGh.key(args) == f"{API}/commits/{MERGE}":
                inner.calls.append(list(args))
                raise TypeError("unexpected shape")
            return inner(args)

        err = io.StringIO()
        code = Guard(gh=flaky, sleep=lambda s: None, environ={"MERGEABLE_SLEEP": "0"}, out=io.StringIO(), err=err).run(
            ["7", HEAD, str(self._listing())])
        self.assertEqual(code, 3, err.getvalue())
        self.assertEqual(len(inner.writes), 1)

    def test_malformed_responses_after_the_merge_exit_3(self):
        for key, body in ((f"{API}/commits/{MERGE}", {"parents": [{"sha": OTHER}, "x"]}),
                          (f"{API}/commits/{MERGE}", ["not", "an", "object"]),
                          (f"{API}/commits/{MERGE}/check-runs?per_page=100", [[{"check_runs": [None]}]]),
                          (f"{API}/commits/{MERGE}/check-runs?per_page=100", {"__raw__": "nope"})):
            with self.subTest(key=key, body=body):
                routes = scenario()
                routes[key] = [body]
                code, out, err, fake = self.guard(routes)
                self.assertEqual(code, 3, err)
                self.assertEqual(len(fake.writes), 1)

    def _listing(self) -> Path:
        listing = self.tmp / "r.txt"
        listing.write_text("README.md\n")
        return listing


class RecheckTests(GuardTestCase):
    """The default branch and the PR are read again right before the merge call."""

    def test_a_default_branch_that_moved_during_the_checks_is_refused(self):
        moved = {"ref": "refs/heads/main", "object": {"sha": OTHER, "type": "commit"}}
        code, out, err, fake = result = self.guard(scenario(recheck_ref=moved))
        self.assertRefused(result, "the default branch moved")
        self.assertIn("rerun the guard", err)

    def test_a_pr_whose_head_or_base_changed_is_refused(self):
        for pr in (pull_request(head={"sha": OTHER, "ref": BRANCH, "repo": {"full_name": REPO}}),
                   pull_request(base={"ref": "release"}), pull_request(state="closed"), pull_request(draft=True)):
            with self.subTest(pr=pr):
                self.assertRefused(self.guard(scenario(recheck_pr=pr)), "changed during the checks")

    def test_a_base_that_advances_during_the_final_poll_is_refused(self):
        advanced = pull_request(base={"ref": "main", "sha": OTHER})
        routes = scenario(recheck_prs=[pull_request(mergeable_state="unknown"), advanced])
        self.assertRefused(self.guard(routes), f"base commit {OTHER[:7]}, not the {DEFAULT_SHA[:7]} the policy was read at")
        self.assertRefused(self.guard(scenario(recheck_pr=pull_request(base={"ref": "main"}))), "base commit None")

    def test_the_default_branch_is_read_again_after_the_final_poll(self):
        moved = {"ref": "refs/heads/main", "object": {"sha": OTHER, "type": "commit"}}
        routes = scenario(recheck_prs=[pull_request(mergeable_state="unknown"), pull_request()], recheck_ref=moved)
        code, out, err, fake = result = self.guard(routes)
        self.assertRefused(result, "the default branch moved")
        keys = [FakeGh.key(c) for c in fake.calls]
        self.assertEqual(keys[-1], f"{API}/git/ref/heads/main")
        self.assertEqual(keys[-3:-1], [f"{API}/pulls/7", f"{API}/pulls/7"])

    def test_a_final_read_that_is_no_longer_clean_is_refused(self):
        self.assertRefused(self.guard(scenario(recheck_pr=pull_request(mergeable_state="unstable"))),
                           "mergeable_state unstable")

    def test_a_final_read_that_is_unknown_is_polled_again(self):
        code, out, err, fake = result = self.guard(scenario(recheck_prs=[pull_request(mergeable_state="unknown"),
                                                                         pull_request()]))
        self.assertMerged(result)
        self.assertRefused(self.guard(scenario(recheck_prs=[pull_request(mergeable_state="unknown")] * 2)),
                           "mergeable_state unknown")

    def test_every_pr_condition_is_checked_again(self):
        for pr, needle in (
                (pull_request(head={"sha": HEAD, "ref": BRANCH, "repo": {"full_name": "evil/widget"}}), "head repository evil/widget"),
                (pull_request(head={"sha": HEAD, "ref": "other", "repo": {"full_name": REPO}}), "head branch other"),
                (pull_request(head={"sha": HEAD, "ref": BRANCH, "repo": None}), "head repository <deleted>"),
                (pull_request(changed_files=5), "5 changed files, not 1")):
            with self.subTest(needle=needle):
                self.assertRefused(self.guard(scenario(recheck_pr=pr)), needle)

    def test_the_recheck_comes_right_before_the_merge_call(self):
        code, out, err, fake = result = self.guard()
        self.assertMerged(result)
        keys = [FakeGh.key(c) for c in fake.calls]
        at = keys.index(f"{API}/pulls/7/merge")
        self.assertEqual(keys[at - 2:at], [f"{API}/pulls/7", f"{API}/git/ref/heads/main"])


class StatusPaginationTests(GuardTestCase):
    def test_an_agent_review_past_the_first_hundred_contexts_is_found(self):
        others = [review(context=f"ci/{i}", status_id=i + 10) for i in range(100)]
        routes = scenario()
        routes[f"{API}/commits/{HEAD}/statuses?per_page=100"] = [[others, [review(status_id=5)]]]
        self.assertMerged(self.guard(routes))

    def test_the_context_is_compared_without_case(self):
        routes = scenario()
        routes[f"{API}/commits/{HEAD}/statuses?per_page=100"] = [[[review(status_id=3)],
                                                                 [review(state="failure", status_id=9, context="Agent-Review")]]]
        self.assertRefused(self.guard(routes), "is failure")
        self.assertMerged(self.guard(scenario(statuses=[review(context="AGENT-REVIEW")])))

    def test_the_newest_agent_review_across_pages_wins(self):
        routes = scenario()
        routes[f"{API}/commits/{HEAD}/statuses?per_page=100"] = [[[review(state="failure", status_id=9)],
                                                                 [review(status_id=3)]]]
        self.assertRefused(self.guard(routes), "is failure")


class AfterMergePrTests(GuardTestCase):
    def test_a_pr_that_does_not_read_merged_exits_3(self):
        self.assertExit(self.guard(scenario(after_pr=pull_request(state="closed", merged=False))), 3,
                        "does not read as merged", merged=True)

    def test_a_base_retargeted_between_the_read_and_the_write_exits_3(self):
        after = pull_request(state="closed", merged=True, base={"ref": "release"})
        self.assertExit(self.guard(scenario(after_pr=after)), 3, "was merged into 'release', not main", merged=True)

    def test_a_merged_pr_without_a_merge_commit_sha_exits_3(self):
        after = pull_request(state="closed", merged=True)
        self.assertExit(self.guard(scenario(after_pr=after)), 3, "names the merge commit None", merged=True)

    def test_parents_without_valid_shas_exit_3(self):
        for parents in ([{"sha": HEAD}, {"sha": HEAD.upper()}], [{"sha": "x"}, {"sha": HEAD}], [{}, {"sha": HEAD}]):
            with self.subTest(parents=parents):
                self.assertExit(self.guard(scenario(commit={"parents": parents})), 3, "no valid sha", merged=True)

    def test_another_merge_commit_exits_3(self):
        after = pull_request(state="closed", merged=True, merge_commit_sha=OTHER)
        self.assertExit(self.guard(scenario(after_pr=after)), 3, "names the merge commit", merged=True)


class IsolationTests(unittest.TestCase):
    def test_pythonpath_cannot_replace_the_guard_modules_under_isolated_mode(self):
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            evil = Path(tmp)
            marker = evil / "imported"
            for name in ("review_tier", "_lib"):
                (evil / f"{name}.py").write_text(f"open({str(marker)!r}, 'a').write({name!r})\nraise SystemExit(99)\n")
            env = {**os.environ, "PYTHONPATH": str(evil)}
            probe = ("import runpy, sys; sys.argv = ['merge_guarded.py', '--help']; "
                     f"runpy.run_path({str(ROOT / 'tools' / 'merge_guarded.py')!r}, run_name='__main__')")
            for args in ([sys.executable, "-I", "-B", str(ROOT / "tools" / "merge_guarded.py"), "--help"],
                         [sys.executable, "-B", str(ROOT / "tools" / "merge_guarded.py"), "--help"],
                         [sys.executable, "-I", "-B", "-c", probe]):
                with self.subTest(args=args[1:3]):
                    r = subprocess.run(args, cwd=evil, env=env, capture_output=True, text=True, timeout=60)
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertIn("Source consistency check", r.stdout)
                    self.assertFalse(marker.exists(), "a module from PYTHONPATH or the current folder was imported")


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
