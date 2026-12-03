# Review tiers

A review tier says how much independent review a pull request needs before it can merge. It is not a model tier. Compute it from the diff against the base branch with the project's review-tier tool; if the project has a merge guard, the guard computes its own floor from the same diff, so never post a tier below it.

## Compute it

```
python3 tools/review_tier.py --base <base> [--head <ref>] [--json]
```

The tool reads `git diff --numstat` and `git diff --name-status` of `<base>...<head>` (default `origin/main` and `HEAD`) and prints the tier and its reasons. It exits 0 with a tier, or 2 when git or its arguments fail. It reads the project's list of sensitive paths from `.github/sensitive-paths.txt` when the repository has one, else from `agents/sensitive-paths.txt`; `--sensitive FILE` names another. A project without the tool computes the same thing by hand from the inputs below.

## What it computes

- Changed lines: added plus deleted, from `git diff --numstat <base>...HEAD`. A binary file shows `-`: it counts as over the limit.
- File list: `git diff --name-status <base>...HEAD`. Markdown means every changed file ends in `.md`. A renamed or copied file is judged by its old path too, so renaming `x.py` to `x.md` is not Markdown-only.
- Deletions: a deleted file. A rename counts as a deletion plus an addition, so it is Tier 2.
- Sensitive paths: the lines of the sensitive-path list; both the old and the new path of a rename are matched. One pattern per line; blank lines and `#` comments are ignored. A name ending in `/` is a directory prefix and a name without `*` is an exact path. `*` matches within one path segment, `**` crosses directories, and a pattern with `*` that ends in `/` is a prefix as well. Other regex characters are literal. The shipped default list covers agent instructions and the harness, CI, the project's tools, `justfile`, the Copier answers file, dependency manifests and lockfiles. Edit it to fit the project: it lives under `agents/`, so a change to it is Tier 2 itself. If a project has no list, treat as sensitive: agent instructions and the agent harness, CI and workflows, the merge policy and its tooling, dependency manifests, project tooling and generator configuration.

## Tiers

| Tier | When | Review | Who posts `agent-review` |
|---|---|---|---|
| 0 | About 50 changed lines or fewer, every changed file Markdown, no sensitive path, no deleted file | Builder self-check and CI | The builder |
| 1 | About 300 changed lines or fewer, no sensitive path, no deleted file. Any short non-Markdown change is at least tier 1 | Independent reviewer, same vendor as the builder, fresh context | The reviewer |
| 2 | More than 300 changed lines, or any sensitive path, or any deleted or renamed file | Reviewer from a different vendor than the builder, plus a security lens | The reviewer |

You may raise a tier, for example for a change that is short but risky. You never lower one.

## The status

The status is a commit status named `agent-review` on the exact head commit. Its description is `tier=<0|1|2> reviewer=<vendor>/<model> verdict=pass`, and it is at most 140 characters. For tier 0 the builder names itself as the reviewer. On GitHub:

```
gh api repos/<owner>/<repo>/statuses/<HEAD_SHA> -f state=success -f context=agent-review -f description='tier=<n> reviewer=<vendor>/<model> verdict=pass'
```

- Only the one who did the review posts it, and names its own vendor and model. You never post it for a reviewer.
- When it posts the status, the reviewer also records the reviewed-files manifest with the command below: the paths of the diff it reviewed, from the same commits, literally, sorted, one per line, nothing else in the file. The two shas go in the file name, never in the file. Before it posts, it compares the manifest with the live list with the reconcile block below; if they differ or the read fails, it reviews the difference first or does not post. This reconcile step is the only use of the live list: never make the manifest from it. Its handoff names the file and its path. The merge guard compares it with the live list again; nobody makes it at merge time.
- For a blocking finding the reviewer posts as the "Severity and verdict" section of `briefs.md` says.
- The status is the pull request's record. The work item keeps its own: the `done` move writes `review_tier`, `reviewed_by` and `reviewed_agent` into the item's front matter (`agents/protocols/lifecycle.md`), and the tool refuses a tier-1 or tier-2 `done` by the role that built the item, and (when both agents are recorded) the same agent at tier 1 and the same vendor at tier 2. Like the status, the record is self-declared: an audit aid, not proof of identity.
- A push to the branch makes the status stale. Recompute the tier on the new diff, have the delta re-reviewed and have the status posted again on the new head.

The reviewed-files manifest: run this in your checkout with `BASE` and `HEAD` set to the two shas you reviewed and `N` to the pull request number. It writes into `MANIFEST_DIR` (default `${TMPDIR:-/tmp}`), outside the checkout, and runs Python with `-I -B`, so nothing in the checkout is imported and no bytecode is written. It reads `git diff --name-only -z`, so quotes, backslashes and tabs in a name stay literal. It stops on a git error and on a current filename holding a line break, which no manifest can list (a rename's old path is not in the manifest), and then writes no manifest:

```bash
# reviewed-files manifest: set BASE, HEAD and N first (MANIFEST_DIR is optional).
out="${MANIFEST_DIR:-${TMPDIR:-/tmp}}/reviewed-files-$N-$BASE-$HEAD.txt"
python3 -I -B - "$BASE...$HEAD" > "$out.tmp" <<'PY' && mv "$out.tmp" "$out" && echo "manifest: $out"
import subprocess, sys
names = subprocess.run(["git", "diff", "--name-only", "-z", sys.argv[1]], check=True, capture_output=True).stdout.split(b"\0")[:-1]
if any(b"\n" in name or b"\r" in name for name in names):
    sys.exit("a current filename holds a line break, so no manifest can list it")
sys.stdout.buffer.write(b"".join(name + b"\n" for name in sorted(names)))
PY
```

The reconcile step: run it with `bash` and `REPO`, `N` and `MANIFEST` set. It reads every page of the live list into a file first; a page that fails to load makes it exit non-zero, never report a match. Only then does it sort and compare:

```bash
# reviewed-files reconcile: set REPO (owner/repo), N and MANIFEST first.
set -euo pipefail
live=$(mktemp "${TMPDIR:-/tmp}/live-files.XXXXXX")
trap 'rm -f "$live"' EXIT
gh api --paginate "repos/$REPO/pulls/$N/files" --jq '.[].filename' > "$live" || { echo "ERROR: cannot read every page of the live list" >&2; exit 1; }
LC_ALL=C sort "$live" | diff - "$MANIFEST"
echo "MATCH: the live list is the reviewed list"
```
