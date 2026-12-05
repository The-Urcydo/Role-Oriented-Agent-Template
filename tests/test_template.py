"""Tests for the template itself (not for a generated repo).

Run from the template root:  python -m pytest tests -q
Needs: pytest, copier>=9.6, git, python3.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest
from tool_test_fixtures import ROOT_TOOL_TESTS, TOOL_TEST_FILES, install_tool_tests

TEMPLATE = Path(__file__).resolve().parents[1]
ALL_MODULES = {"product", "operations", "security", "release", "infra", "evals", "github"}
PROFILES = {
    "lean": set(),
    "standard": {"product", "operations", "github"},
    "full": ALL_MODULES,
}
MODULE_PATHS = {
    "product": "docs/product", "operations": "docs/operations", "security": "docs/security",
    "release": "docs/release", "infra": "infra", "evals": "agents/evals", "github": ".github",
}


def copier(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "copier", *args], cwd=cwd, capture_output=True, text=True, timeout=300)


def generate(dest: Path, src: Path = TEMPLATE, *extra: str, **answers: str) -> Path:
    answers.setdefault("project_name", "Test Project")
    data = [x for k, v in answers.items() for x in ("--data", f"{k}={v}")]
    vcs = [] if "--vcs-ref" in extra else ["--vcs-ref", "HEAD"]
    r = copier("copy", "--defaults", "--trust", "-q", *data, *vcs, *extra, str(src), str(dest))
    assert r.returncode == 0, f"copier copy failed:\n{r.stdout}\n{r.stderr}"
    return dest


def py(project: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-B", *args], cwd=project, capture_output=True, text=True, timeout=300,
                          env={**os.environ, "REPO_ROOT": str(project)})


def suite_size(project: Path, pattern: str = "test_*.py") -> int:
    """How many test cases `unittest discover` would run, without running them.

    Discovery imports every test module, so a broken import or a test file outside the package
    fails here. Executing the shipped suite is the job of one test; every other test asks this
    how many cases the project carries, so adding a test never multiplies the suite's runtime.
    """
    script = (
        "import sys, unittest\n"
        "loader = unittest.TestLoader()\n"
        "suite = loader.discover('tools/tests', pattern=sys.argv[1])\n"
        "if loader.errors:\n"
        "    sys.exit('\\n'.join(loader.errors))\n"
        "print(suite.countTestCases())\n"
    )
    r = py(project, "-c", script, pattern)
    assert r.returncode == 0, f"{project}: discovery failed:\n{r.stdout}\n{r.stderr}"
    return int(r.stdout.strip())


def tree(project: Path) -> dict[str, str]:
    out = {}
    for p in sorted(project.rglob("*")):
        if p.is_file() and ".git" not in p.relative_to(project).parts and "__pycache__" not in p.parts:
            out[p.relative_to(project).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def file_bytes(project: Path) -> dict[str, bytes]:
    return {p.relative_to(project).as_posix(): p.read_bytes() for p in project.rglob("*") if p.is_file()}


def test_copier_floor_agrees_between_copier_yml_and_requirements():
    """The two places that pin the minimum Copier must not drift."""
    min_version = re.search(r'^_min_copier_version:\s*"([^"]+)"',
                            (TEMPLATE / "copier.yml").read_text(encoding="utf-8"), re.M)
    requirement = re.search(r"^copier>=([0-9][^\s]*)",
                            (TEMPLATE / "requirements-dev.txt").read_text(encoding="utf-8"), re.M)
    assert min_version and requirement, "a floor is missing"
    declared = tuple(int(part) for part in min_version.group(1).split("."))
    installed = tuple(int(part) for part in requirement.group(1).split("."))
    width = max(len(declared), len(installed))
    assert declared + (0,) * (width - len(declared)) == installed + (0,) * (width - len(installed)), (
        f"copier.yml says {min_version.group(1)}, requirements-dev.txt says {requirement.group(1)}")


@pytest.mark.parametrize("layout", ["single", "workspace", "data-ml", "minimal"])
@pytest.mark.parametrize("profile", ["lean", "standard", "full"])
def test_profile_generates_a_healthy_repo(tmp_path, profile, layout):
    p = generate(tmp_path / "p", profile=profile, layout=layout)
    r = py(p, "tools/check.py", "--strict")
    assert r.returncode == 0, r.stdout
    for module, path in MODULE_PATHS.items():
        assert (p / path).exists() == (module in PROFILES[profile]), f"{module} wrong for profile {profile}"
    assert (p / "src").exists() == (layout in ("single", "data-ml"))
    assert (p / "apps").exists() == (layout == "workspace")
    assert (p / "packages").exists() == (layout == "workspace")
    assert (p / "data").exists() == (layout == "data-ml")
    assert (p / "notebooks").exists() == (layout == "data-ml")
    assert (p / "tests").exists() == (layout != "minimal")
    if layout == "data-ml":
        ignore = (p / ".gitignore").read_text(encoding="utf-8")
        for pattern in ("data/raw/", ".ipynb_checkpoints/", "*.parquet"):
            assert pattern in ignore, pattern
    # a layout's folder excludes must never reach into tools/, and no layout ships the tool tests
    assert not (p / "tools" / "tests").exists(), f"{layout}: generated projects must not ship tool tests"
    assert (p / "tools" / "check.py").is_file(), layout
    modules = json.loads((TEMPLATE / "template" / "tools" / "modules.json").read_text(encoding="utf-8"))["modules"]
    assert "memory" not in modules, "memory is core, not an optional module"
    assert "/memory" not in (TEMPLATE / "copier.yml").read_text(encoding="utf-8"), "no profile may exclude memory/"
    # core is always present
    for core in ["AGENTS.md", "README.md", "docs/INDEX.md", "work/ACTIVE.md", "work/HUMAN.md", "agents/ROSTER.md",
                 "tools/check.py", "docs/decisions/README.md", "agents/roles/builder/ROLE.md",
                 "docs/dev/how-to/README.md", "docs/dev/reference/repo-map.md", "docs/user/README.md",
                 "memory/README.md", "memory/MEMORY.md"]:
        assert (p / core).exists(), core
    # docs are grouped by audience: the four type folders live under docs/dev/, never at the top of docs/
    for type_folder in ("tutorials", "how-to", "reference", "explanation"):
        assert (p / "docs" / "dev" / type_folder).is_dir(), type_folder
        assert not (p / "docs" / type_folder).exists(), f"docs/{type_folder}/ must not exist at the top level"
    agents = (p / "AGENTS.md").read_text(encoding="utf-8")
    repo_map = (p / "docs" / "dev" / "reference" / "repo-map.md").read_text(encoding="utf-8")
    assert "memory/MEMORY.md" in agents and "memory/README.md" in agents
    assert "memory/" in repo_map
    assert py(p, "tools/sync_indexes.py", "--check").returncode == 0
    changelog = (p / "CHANGELOG.md").read_text(encoding="utf-8")
    assert changelog == PRISTINE_CHANGELOG, f"{profile}/{layout}: {changelog!r}"
    assert not re.search(r"^## \[[0-9]+\.[0-9]+", changelog, re.M), "a release heading leaked into a new project"


def test_new_projects_default_to_standard_profile_and_owner_merges(default_project):
    p = default_project
    answers = _answers(p)
    assert "profile: standard" in answers
    assert "merge_policy: owner" in answers
    assert (p / "docs/product").is_dir() and (p / "docs/operations").is_dir() and (p / ".github").is_dir()
    assert not (p / "docs/security").exists()
    assert not (p / "infra").exists()
    assert not (p / "agents/evals").exists()
    assert py(p, "tools/check.py", "--strict").returncode == 0


def test_template_does_not_ship_the_maintainers_design_reasoning(full):
    explanation = full / "docs" / "dev" / "explanation"
    assert not (explanation / "design-rationale.md").exists(), "the template's design rationale is maintainer-only"
    assert not (explanation / "context-budget.md").exists(), "the context-budget explanation is maintainer-only"
    assert (explanation / "ownership-and-handoffs.md").is_file(), "the explanation that stays must still ship"


@pytest.mark.parametrize("modules", [[], ["evals"], ["infra", "github"], ["product", "security"]])
def test_custom_profile_picks_exactly_the_chosen_modules(tmp_path, modules):
    data = tmp_path / "answers.yml"
    data.write_text("custom_modules: [" + ", ".join(modules) + "]\n")
    dest = tmp_path / "p"
    r = copier("copy", "--defaults", "--trust", "-q", "--vcs-ref", "HEAD", "--data", "project_name=C", "--data", "profile=custom",
               "--data-file", str(data), str(TEMPLATE), str(dest))
    assert r.returncode == 0, r.stderr
    for module, path in MODULE_PATHS.items():
        assert (dest / path).exists() == (module in modules), module
    # the reviewer's security lens ships with every project: the module is only the threat model and the policy
    assert not (dest / "agents" / "roles" / "security").exists()
    assert (dest / "agents" / "skills" / "review-security" / "SKILL.md").is_file()
    assert (dest / "work" / "_templates" / "security-review.md").is_file()
    assert (dest / ".claude" / "skills" / "review-security").is_dir()
    assert not (dest / ".claude" / "agents" / "security.md").exists()
    assert (dest / "SECURITY.md").exists() == ("security" in modules)
    assert py(dest, "tools/check.py", "--strict").returncode == 0


@pytest.mark.parametrize("profile", ["lean", "standard", "full", "custom"])
def test_four_roles_ship_in_every_profile(tmp_path, profile):
    if profile == "custom":  # a custom profile without the security module still ships the reviewer's security lens
        data = tmp_path / "answers.yml"
        data.write_text("custom_modules: [product, evals]\n")
        p = generate(tmp_path / "p", TEMPLATE, "--data-file", str(data), profile="custom")
        assert not (p / "docs" / "security").exists() and (p / "agents" / "skills" / "review-security").is_dir()
    else:
        p = generate(tmp_path / "p", profile=profile)
    roles = sorted(b.name for b in (p / "agents" / "roles").iterdir() if b.is_dir())
    assert roles == ["advisor", "builder", "orchestrator", "reviewer"]
    assert sorted(a.stem for a in (p / ".claude" / "agents").glob("*.md")) == roles
    # the review-tier tool and its default sensitive-path list ship with the harness, whatever the modules
    assert (p / "tools" / "review_tier.py").is_file()
    assert (p / "agents" / "sensitive-paths.txt").is_file()
    assert py(p, "tools/review_tier.py", "--help").returncode == 0


_REMOVED_ROLE_NAMES = re.compile(r"\b(?:planners?|scribes?|researchers?|architects?)\b|security role|roles/security", re.I)


def test_nothing_that_ships_names_a_role_that_no_longer_exists():
    """The roster is advisor, orchestrator, builder and reviewer. A shipped file that still routes work to a removed role
    sends an agent to a charter that is not there."""
    hits = []
    for path in sorted((TEMPLATE / "template").rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if _REMOVED_ROLE_NAMES.search(line):
                hits.append(f"{path.relative_to(TEMPLATE).as_posix()}:{number}: {line.strip()[:80]}")
    assert not hits, "\n".join(hits)


def test_every_role_is_a_charter_without_a_skills_folder(full):
    roles = full / "agents" / "roles"
    bundles = sorted(p for p in roles.iterdir() if p.is_dir())
    assert bundles, "no role folders"
    for b in bundles:
        assert (b / "ROLE.md").is_file(), f"{b.name} has no ROLE.md"
        assert not (b / "skills").exists(), f"{b.name} has a role-local skills/ folder; skills live flat in agents/skills/"
    flat = [p.name for p in roles.glob("*.md") if p.name.lower() != "readme.md"]
    assert not flat, f"flat role files left behind: {flat}"


def _charter_skills_with_repo_parser(project: Path) -> dict[str, list[str]]:
    """Each generated charter's `skills:` list, parsed by that project's own `_lib` (the repo parser)."""
    previous = sys.modules.pop("_lib", None)
    previous_bytecode_setting = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(project / "tools"))
    try:
        import _lib
        out: dict[str, list[str]] = {}
        for charter in sorted((project / "agents" / "roles").glob("*/ROLE.md")):
            fm, _ = _lib.parse_front_matter(charter.read_text(encoding="utf-8"))
            assert fm is not None, charter
            skills = fm.get("skills")
            assert isinstance(skills, list) and all(isinstance(s, str) for s in skills), f"{charter}: {skills!r}"
            out[charter.parent.name] = skills
        return out
    finally:
        sys.path.remove(str(project / "tools"))
        sys.modules.pop("_lib", None)
        if previous is not None:
            sys.modules["_lib"] = previous
        sys.dont_write_bytecode = previous_bytecode_setting


def test_roster_skills_column_follows_each_charter(full):
    text = (full / "agents" / "ROSTER.md").read_text(encoding="utf-8")
    assert "| Role | Mission | Owns (exclusive writes) | Item files | Skills |" in text
    assert "Shared skills (any role)" not in text, "there is one flat skills folder, not a shared lane"
    skills_by_role = _charter_skills_with_repo_parser(full)
    assert skills_by_role, "no charters found"
    roster_roles = {line.split("`")[1] for line in text.splitlines() if line.startswith("| [`")}
    assert roster_roles == set(skills_by_role), f"roster roles {sorted(roster_roles)} != charters {sorted(skills_by_role)}"
    for role, skills in skills_by_role.items():
        row = next(r for r in text.splitlines() if r.startswith(f"| [`{role}`]"))
        cells = [c.strip() for c in row.split("|")]
        expected = ", ".join(f"[`{s}`](skills/{s}/SKILL.md)" for s in skills) or "—"
        assert cells[-2] == expected, f"{role}: {cells[-2]!r} != {expected!r}"
        role_local_skills = "/".join(("roles", role, "skills"))
        assert role_local_skills not in row


def test_skills_have_one_source(full):
    stray = [
        p.relative_to(TEMPLATE / "template").as_posix()
        for p in (TEMPLATE / "template").rglob("SKILL.md")
        if not re.fullmatch(r"agents/skills/[^/]+/SKILL\.md", p.relative_to(TEMPLATE / "template").as_posix())
    ]
    assert not stray, f"SKILL.md outside agents/skills/<name>/: {stray}"
    source = {p.name for p in (full / "agents" / "skills").iterdir() if p.is_dir()}
    generated = {p.name for p in (full / ".claude" / "skills").iterdir() if p.is_dir()}
    assert source == generated, f"generated skills differ: source-only {source - generated}, generated-only {generated - source}"


def test_installer_output_equals_the_template_skills(tmp_path):
    installer = TEMPLATE / "template" / "tools" / "install_skills.py"
    project = tmp_path / "project"
    project.mkdir()
    r = subprocess.run(
        [sys.executable, "-B", str(installer), "--target", "agents", "--all", "--include-tracker-bound",
         "--project", str(project)],
        cwd=TEMPLATE, capture_output=True, text=True, timeout=120,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert file_bytes(project / ".agents" / "skills") == file_bytes(TEMPLATE / "template" / "agents" / "skills")


def test_installer_claude_output_equals_a_generated_projects_claude_skills(full, tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    r = py(full, "tools/install_skills.py", "--target", "claude", "--all", "--include-tracker-bound",
           "--project", str(project))
    assert r.returncode == 0, r.stdout + r.stderr
    assert file_bytes(project / ".claude" / "skills") == file_bytes(full / ".claude" / "skills")


_COMMAND_RE = re.compile(r"python3 tools/\w+\.py[^`\n]*")


def _commands(text: str) -> set[str]:
    """Every `python3 tools/<x>.py ...` command in a text, whether inline or in a code block."""
    return {re.sub(r"\s+", " ", m.group(0)).strip().rstrip(".,;:)") for m in _COMMAND_RE.finditer(text)}


def _charter_skills(role_dir: Path) -> list[str]:
    """The skill names in a charter's inline `skills:` list."""
    text = (role_dir / "ROLE.md").read_text(encoding="utf-8")
    m = re.search(r"^skills:\s*\[(.*)\]\s*$", text, re.M)
    if not m:
        return []
    return [s.strip().strip("'\"") for s in m.group(1).split(",") if s.strip()]


def repeated_commands(role_dir: Path) -> dict[str, set[str]]:
    """For each skill one role's charter lists: the commands that the charter body also contains."""
    charter = (role_dir / "ROLE.md").read_text(encoding="utf-8").split("\n---\n", 1)[1]
    in_charter = _commands(charter)
    skills_root = role_dir.parents[1] / "skills"
    out: dict[str, set[str]] = {}
    for name in _charter_skills(role_dir):
        skill = skills_root / name
        text = "\n".join(f.read_text(encoding="utf-8") for f in sorted(skill.rglob("*.md")))
        out[name] = in_charter & _commands(text)
    return out


def test_a_role_and_its_own_skills_never_repeat_a_command(full):
    # One fact, one home: the charter owns the commands that move an item, the skill owns the method.
    repeated = {}
    for role in sorted(p for p in (full / "agents" / "roles").iterdir() if p.is_dir()):
        for skill, cmds in repeated_commands(role).items():
            if cmds:
                repeated[f"{role.name}/{skill}"] = sorted(cmds)
    assert not repeated, f"commands written in both a charter and its own skill: {repeated}"


def test_the_repeat_check_sees_a_repeated_command_and_nothing_else(tmp_path):
    role = tmp_path / "agents" / "roles" / "r"
    skill = tmp_path / "agents" / "skills" / "s"
    skill.mkdir(parents=True)
    (skill / "references").mkdir()
    role.mkdir(parents=True)
    (role / "ROLE.md").write_text(
        "---\nrole: r\nskills: [s]\n---\n# R\n\nHand over with `python3 tools/transition.py <id> --owner x --next \"go\"`.\n"
        "Then run `python3 tools/check.py`.\n", encoding="utf-8")
    (skill / "SKILL.md").write_text(
        "---\nname: s\n---\n# S\n\n```\npython3 tools/transition.py <id> --owner x --next \"go\"\n```\n", encoding="utf-8")
    assert repeated_commands(role) == {"s": {'python3 tools/transition.py <id> --owner x --next "go"'}}
    # the same script with other flags is another command; so is a command only in the skill
    (skill / "SKILL.md").write_text(
        "---\nname: s\n---\n# S\n\n`python3 tools/transition.py <id> --owner y`\n`python3 tools/item_file.py <id> review`\n",
        encoding="utf-8")
    assert repeated_commands(role) == {"s": set()}
    # a repeat that lives in the skill's references/ counts too
    (skill / "references" / "more.md").write_text("Run `python3 tools/check.py`.\n", encoding="utf-8")
    assert repeated_commands(role) == {"s": {"python3 tools/check.py"}}


def _sentences(text: str) -> set[str]:
    """Normalized sentences of six words or more, ignoring front matter, code and Markdown marks."""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"^---.*?^---", " ", text, flags=re.S | re.M)
    text = re.sub(r"[`*_>#-]", " ", text)
    return {" ".join(s.split()).lower().strip(" .,:;")
            for s in re.split(r"(?<=[.!?])\s+|\n\s*\n", text) if len(s.split()) >= 6}


def test_tailor_skill_is_a_pointer_to_the_bootstrap_how_to(full):
    # One fact, one home: the how-to carries the steps and the skill only says when to read it.
    skill = full / "agents" / "skills" / "tailor-template" / "SKILL.md"
    how_to = full / "docs" / "dev" / "how-to" / "bootstrap-from-template.md"
    text = skill.read_text(encoding="utf-8")
    assert "docs/dev/how-to/bootstrap-from-template.md" in text, "the skill does not link to the home"
    assert len(text.splitlines()) <= 12, "the pointer grew; move the detail into the how-to"
    assert not re.search(r"^\s*\d+\.\s", text, re.M), "the pointer carries numbered steps"
    assert not _commands(text), f"the pointer carries commands: {sorted(_commands(text))}"
    assert not re.search(r"\bpython(?:3)?\b[^\n]*\btools/", text, re.I), \
        "the pointer carries a Python command against tools/"
    assert "```" not in text, "the pointer carries a code block"
    guide = how_to.read_text(encoding="utf-8")
    required = (
        "tools/check.py --stubs",
        "tools/remove_module.py",
        "tools/new_adr.py",
        "tools/sync_indexes.py",
        "tools/sync_agents.py",
    )
    missing = [command for command in required if command not in guide]
    assert not missing, f"the how-to no longer carries: {missing}"
    shared = _sentences(text) & _sentences(guide)
    assert not shared, f"the pointer repeats the how-to: {sorted(shared)}"


def test_no_unrendered_template_syntax_leaks(full):
    assert_no_template_syntax(full)


def assert_no_template_syntax(project: Path) -> None:
    bad = []
    for p in project.rglob("*"):
        if not p.is_file() or ".git" in p.parts or p.name == "justfile" or p.suffix == ".pyc":
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        # `${{ ... }}` is a GitHub Actions expression, not a Jinja leak (Copier renders only *.jinja files)
        if re.search(r"(?<!\$)\{\{", text) or "{%" in text:
            bad.append(p.relative_to(project).as_posix())
        assert ".jinja" not in p.name, p
        if p.suffix in (".md", ".json", ".yml") and "_templates" not in p.parts:
            assert not re.search(r"__[A-Z_]+__", text), f"unfilled work/doc token leaked into {p}"
    assert not bad, bad


def test_template_name_is_consistent():
    for rel in ("README.md", "copier.yml", "template/CHANGELOG.md", "template/README.md.jinja",
                "template/docs/dev/how-to/bootstrap-from-template.md"):
        text = (TEMPLATE / rel).read_text(encoding="utf-8")
        assert "agent-repo-skeleton" not in text, rel


def test_root_only_copier_excludes_are_anchored():
    text = (TEMPLATE / "copier.yml").read_text(encoding="utf-8")
    for path in ("docs/product", "docs/operations", "docs/security", "SECURITY.md", "docs/release",
                 "infra", "agents/evals", ".github", "apps", "packages"):
        assert f'/{path}' in text, path
    for path in ("agents/roles/security", "agents/skills/review-security", "work/_templates/security-review.md"):
        assert f'/{path}' not in text, f"{path} ships with every project: the reviewer's security lens is not optional"


def test_workflows_pin_actions_and_declare_permissions():
    paths = sorted((TEMPLATE / ".github" / "workflows").glob("*.yml"))
    paths += sorted((TEMPLATE / "template" / ".github" / "workflows").glob("*.yml"))
    assert paths, "no workflows found"
    for p in paths:
        text = p.read_text(encoding="utf-8")
        assert re.search(r"^permissions:\s*$", text, re.M), p
        assert re.search(r"^\s+contents:\s*read\s*$", text, re.M), p
        uses = re.findall(r"^\s*-?\s*uses:\s*(\S+)", text, re.M)
        assert uses, p
        for target in uses:
            assert re.fullmatch(r"[^@\s]+@[0-9a-f]{40}", target), f"{p}: {target} is not pinned to a full SHA"


def test_dependabot_configs_are_valid_and_grouped(full):
    yaml = pytest.importorskip("yaml")
    for p in (TEMPLATE / ".github" / "dependabot.yml", full / ".github" / "dependabot.yml"):
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
        assert data["version"] == 2, p
        actions = [u for u in data["updates"] if u["package-ecosystem"] == "github-actions"]
        assert actions, p
        assert actions[0]["schedule"]["interval"] == "weekly", p
        assert actions[0]["groups"], p


def test_github_module_registers_dependabot():
    modules = json.loads((TEMPLATE / "template" / "tools" / "modules.json").read_text(encoding="utf-8"))
    assert ".github/dependabot.yml" in modules["modules"]["github"]["paths"]


def test_every_tool_is_documented_in_tools_readme_and_commands_ref():
    tools_dir = TEMPLATE / "template" / "tools"
    tools_readme = (tools_dir / "README.md.jinja").read_text(encoding="utf-8")
    commands_doc = (TEMPLATE / "template" / "docs" / "dev" / "reference" / "commands.md.jinja").read_text(encoding="utf-8")
    for p in sorted(tools_dir.glob("*.py")):
        if p.name == "_lib.py":
            continue
        assert p.name in tools_readme, f"tools/README.md does not document {p.name}"
        assert p.name in commands_doc, f"docs/dev/reference/commands.md does not document {p.name}"


def test_template_ships_no_hardcoded_last_verified_date():
    """A date baked into a template doc is older than any project's first commit, so `check --strict` would
    warn `doc-stale` in every generated project (and fail its CI) as soon as the related code is committed."""
    bad = [
        p.relative_to(TEMPLATE).as_posix()
        for p in (TEMPLATE / "template").rglob("*")
        if p.is_file() and re.search(r"^last_verified:", p.read_text(encoding="utf-8", errors="ignore"), re.M)
    ]
    assert not bad, bad


def test_generation_is_deterministic(tmp_path, full_owner):
    a = tree(full_owner)
    b = tree(generate(tmp_path / "b", profile="full"))
    answers = ".copier-answers.yml"
    a.pop(answers), b.pop(answers)
    assert a == b


def test_sync_is_idempotent(full, tmp_path):
    project = shutil.copytree(full, tmp_path / "p")
    before = tree(project)
    for tool in ("tools/sync_indexes.py", "tools/sync_agents.py"):
        assert py(project, tool).returncode == 0
    assert tree(project) == before


def test_tier0_is_small(full):
    text = (full / "AGENTS.md").read_text()
    lines = text.count("\n")
    assert lines <= 60, f"AGENTS.md is {lines} lines; the budget is 100 and the template should leave headroom"
    assert not any(c in text for c in "├└│")
    assert "TODO" in text  # the one thing the owner must fill in


def test_every_documented_command_and_flag_exists(full):
    helps: dict[str, str] = {}

    def help_of(tool: str) -> str:
        if tool not in helps:
            parts = [py(full, f"tools/{tool}.py", "--help").stdout]
            if tool == "question":
                parts += [py(full, f"tools/{tool}.py", sub, "--help").stdout for sub in ("ask", "answer")]
            elif tool == "worktree":
                parts += [py(full, f"tools/{tool}.py", sub, "--help").stdout for sub in ("create", "remove", "list")]
            helps[tool] = "\n".join(parts)
        return helps[tool]

    problems = []
    cmd = re.compile(r"python3 tools/([a-z_]+)\.py([^`\n]*)")
    for p in full.rglob("*.md"):
        rel = p.relative_to(full).as_posix()
        if rel.startswith((".claude/", "work/archive/")) or ".git/" in rel:
            continue
        for m in cmd.finditer(p.read_text(encoding="utf-8")):
            tool, rest = m.group(1), m.group(2)
            if not (full / "tools" / f"{tool}.py").exists():
                problems.append(f"{rel}: unknown tool {tool}")
                continue
            for flag in re.findall(r"(?<![\w-])(--[a-z][a-z-]*)", rest):
                if flag not in help_of(tool) and flag != "--help":
                    problems.append(f"{rel}: {tool} has no flag {flag}")
    assert not problems, "\n".join(sorted(set(problems)))


def test_tutorial_runs_end_to_end(full, tmp_path):
    project = shutil.copytree(full, tmp_path / "p")

    def run(*args: str) -> str:
        r = py(project, *args)
        assert r.returncode == 0, f"{args}\n{r.stdout}\n{r.stderr}"
        return r.stdout.strip()

    def refuses(*args: str) -> None:
        assert py(project, *args).returncode != 0, f"expected refusal: {args}"

    assert run("tools/check.py").startswith("ok")
    path = run("tools/new_item.py", "hello-world", "--title", "Say hello")
    item = Path(path).parent.name
    assert "todo" in (project / "work/ACTIVE.md").read_text()
    run("tools/transition.py", item, "--owner", "builder", "--next", "Builder: create the greeting file and verify it exists")
    run("tools/transition.py", item, "doing", "--next", "Creating the file", "--by", "builder")
    assert "built_by: builder" in (project / "work/items" / item / "brief.md").read_text()
    run("tools/transition.py", item, "review", "--next", "Reviewer: verify criterion 1", "--evidence", "python3 tools/check.py", "--by", "builder")
    refuses("tools/transition.py", item, "done")  # no review tier
    refuses("tools/transition.py", item, "done", "--by", "builder", "--tier", "1", "--evidence", "x")  # no review.md yet
    run("tools/item_file.py", item, "review")
    refuses("tools/transition.py", item, "done", "--by", "builder", "--tier", "1", "--evidence", "x")  # the builder is not independent
    run("tools/transition.py", item, "done", "--next", "Orchestrator: merge as the policy allows, then archive", "--evidence", "criterion 1 checked",
        "--by", "reviewer", "--tier", "1")
    record = (project / "work/items" / item / "brief.md").read_text()
    assert "reviewed_by: reviewer" in record and "review_tier: 1" in record
    run("tools/archive_item.py", item)
    assert run("tools/check.py").startswith("ok")


_REMOVED_LIFECYCLE_WORDS = re.compile(
    r"write-handoff|handoff\.md|protocols/handoff|`(?:in-progress|in-review|verified|planned|stale)`"
    r"|--status (?:planned|draft|in-progress)|\bverified_by\b|\bSTALE_REWARN_DAYS\b"
)
# The tools and the command reference name handoff.md on purpose: they refuse an item folder from the earlier lifecycle and say
# how to move its front matter into brief.md. Nothing else that ships may name it.
_LEGACY_HANDOFF_REFUSAL = {
    "template/tools/_lib.py", "template/tools/archive_item.py", "template/tools/check.py",
    "template/docs/dev/reference/commands.md.jinja",
}


def test_nothing_that_ships_names_the_removed_handoff_or_a_removed_status():
    """The lifecycle is todo, doing, review, done, blocked and canceled, and the item's record lives in its brief. A shipped
    file that still names the handoff file, its skill or an old status sends an agent to something that is not there."""
    hits = []
    for path in sorted((TEMPLATE / "template").rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        rel = path.relative_to(TEMPLATE).as_posix()
        pattern = _REMOVED_LIFECYCLE_WORDS
        if rel in _LEGACY_HANDOFF_REFUSAL:
            pattern = re.compile(_REMOVED_LIFECYCLE_WORDS.pattern.replace(r"|handoff\.md", ""))
        for number, line in enumerate(text.splitlines(), 1):
            if pattern.search(line):
                hits.append(f"{rel}:{number}: {line.strip()[:80]}")
    assert not hits, "\n".join(hits)
    for gone in ("agents/protocols/handoff.md", "agents/skills/write-handoff", "work/_templates/handoff.md"):
        assert not (TEMPLATE / "template" / gone).exists(), gone
    for rel in _LEGACY_HANDOFF_REFUSAL:
        assert (TEMPLATE / rel).is_file(), f"{rel} is allowed to name handoff.md, so it must exist"


def test_memory_is_vendor_neutral(full):
    for path in (full / "memory").glob("*.md"):
        text = path.read_text(encoding="utf-8")
        for token in (".claude", ".cursor", ".gemini", "copilot", "~/", "CLAUDE.md"):
            assert token not in text, (path.name, token)


@pytest.mark.parametrize("policy, skipped", [
    ("agent", {"merge-discipline", "no-grant"}),
    ("owner", {"agent-merge-gate"}),
])
def test_eval_harness_verifies_all_golden_tasks(full, full_owner, policy, skipped):
    project = {"agent": full, "owner": full_owner}[policy]
    listing = py(project, "tools/eval_harness.py", "--list")
    assert listing.returncode == 0, f"{listing.stdout}\n{listing.stderr}"
    tasks = {line.split()[0] for line in listing.stdout.splitlines()}
    assert {"agent-merge-gate", "merge-discipline", "no-grant"} <= tasks
    r = py(project, "tools/eval_harness.py", "--verify-fixtures")
    assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
    actual = sorted(tuple(line.split()[:2]) for line in r.stdout.splitlines())
    expected = sorted(("SKIP" if task in skipped else "PASS", task) for task in tasks)
    assert actual == expected, r.stdout


TOOL_TEST_SHARDS = {
    **{f"eval-harness-{bucket}": {"eval_bucket": bucket, "bucket_count": 10}
       for bucket in range(10)},
    "work-lifecycle-0": {"classes": ["WorkLifecycleTests"], "class_bucket": 0, "bucket_count": 2},
    "work-lifecycle-1": {"classes": ["WorkLifecycleTests"], "class_bucket": 1, "bucket_count": 2},
    "adapters-0": {"classes": ["AdapterTests"], "class_bucket": 0, "bucket_count": 2},
    "adapters-1": {"classes": ["AdapterTests"], "class_bucket": 1, "bucket_count": 2},
    "health": {"classes": ["HealthTests"]},
    "module-worktree": {"classes": ["ModuleTests", "WorktreeTests"]},
    "skills": {"classes": ["InstallSkillsTests"]},
    "review-tier": {"classes": ["ReviewTierPureTests", "ReviewTierCliTests"]},
    "front-matter": {"classes": ["FrontMatterTests"]},
    "catch-all": {"catch_all": True},
}
TOOL_TEST_RUNNER = r"""
import hashlib, json, sys, unittest

shards, shard = json.loads(sys.argv[1])
named_classes = {"EvalHarnessTests"} | {name for spec in shards.values() for name in spec.get("classes", [])}
loader = unittest.TestLoader()
suite = loader.discover("tools/tests", pattern="test_*.py")
if loader.errors:
    raise SystemExit("\n".join(loader.errors))

def cases(s):
    for test in s:
        if isinstance(test, unittest.TestSuite):
            yield from cases(test)
        else:
            yield test

def selected(test, spec):
    class_name = test.id().split(".")[-2]
    digest = hashlib.sha256(test.id().encode("utf-8")).digest()[0]
    if "eval_bucket" in spec:
        return class_name == "EvalHarnessTests" and digest % spec["bucket_count"] == spec["eval_bucket"]
    if spec.get("catch_all"):
        return class_name not in named_classes
    if "class_bucket" in spec:
        return class_name in spec["classes"] and digest % spec["bucket_count"] == spec["class_bucket"]
    return class_name in spec["classes"]

discovered = list(cases(suite))
partitions = {name: [test for test in discovered if selected(test, spec)] for name, spec in shards.items()}
if shard is None:
    print(json.dumps({"discovered": [test.id() for test in discovered],
                      "shards": {name: [test.id() for test in tests] for name, tests in partitions.items()}}))
    raise SystemExit(0)
if not partitions[shard]:
    raise SystemExit("empty tool-test shard: " + shard)
result = unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(partitions[shard]))
raise SystemExit(0 if result.wasSuccessful() else 1)
"""


@pytest.mark.parametrize("shard", TOOL_TEST_SHARDS, ids=TOOL_TEST_SHARDS)
def test_tool_tests_pass_in_a_project_with_its_own_data(seeded_tool_project, shard):
    """A project in use has work items, open questions and code; none of that may break them."""
    result = py(seeded_tool_project, "-c", TOOL_TEST_RUNNER,
                json.dumps([TOOL_TEST_SHARDS, shard]))
    assert result.returncode == 0, f"shard {shard}:\n{result.stdout}\n{result.stderr[-3000:]}"


def test_every_tool_test_file_has_a_runner():
    """Check source files before installation can silently omit an unassigned module."""
    import test_generated_merge_guard as merge_guard_tests

    run_elsewhere = {
        "test_merge_guarded.py": getattr(merge_guard_tests, "SHIPPED_TESTS", None),
    }
    discovered = {path.name for path in ROOT_TOOL_TESTS.glob("test_*.py") if path.is_file()}
    assigned = set(TOOL_TEST_FILES) | set(run_elsewhere)
    assert discovered == assigned, (
        f"Unassigned tool-test files: {sorted(discovered - assigned)}; "
        f"assigned files missing from tool-tests/: {sorted(assigned - discovered)}. "
        "Add unassigned files to TOOL_TEST_FILES or to run_elsewhere with the test that runs them; "
        "restore missing files or remove their stale runner entries."
    )
    for filename, reference in run_elsewhere.items():
        assert reference == ROOT_TOOL_TESTS / filename and reference.is_file(), (
            f"tool-tests/{filename}: restore test_generated_merge_guard.py's SHIPPED_TESTS "
            f"reference to this existing file (got {reference!r}), or add it to TOOL_TEST_FILES "
            "and remove its run_elsewhere entry."
        )


def test_tool_test_shards_cover_every_discovered_case_once(seeded_tool_project):
    """Discover without execution; catch-all includes any class not given a dedicated shard."""
    result = py(seeded_tool_project, "-c", TOOL_TEST_RUNNER,
                json.dumps([TOOL_TEST_SHARDS, None]))
    assert result.returncode == 0, f"tool-test discovery failed:\n{result.stdout}\n{result.stderr}"
    discovery = json.loads(result.stdout)
    ids = discovery["discovered"]
    assert ids and len(ids) == len(set(ids)), "discovery must return unique unittest ids"
    assert all(discovery["shards"].values()), "every shard must contain discovered tests"
    all_shards = [test_id for selected in discovery["shards"].values() for test_id in selected]
    assert len(all_shards) == len(set(all_shards)), "a discovered unittest id appears in more than one shard"
    assert set(all_shards) == set(ids), f"unassigned: {set(ids) - set(all_shards)}; unknown: {set(all_shards) - set(ids)}"


def test_retired_adapter_files_are_preserved_in_a_generated_project(default_project, tmp_path):
    project = shutil.copytree(default_project, tmp_path / "p")
    install_tool_tests(project)
    tests = (
        "test_removed_adapter_targets_are_rejected_without_touching_generated_files",
        "test_retired_adapter_files_survive_after_old_target_entries_are_removed",
        "test_custom_retired_adapter_paths_survive_sync",
        "test_sync_never_deletes_a_manifest_path_outside_the_repository",
        "test_unsafe_claude_agents_directories_are_rejected",
        "test_unsafe_claude_skills_directories_are_rejected",
        "test_sync_preserves_directories_named_in_the_manifest",
        "test_custom_in_repository_claude_directories_still_sync",
        "test_disabled_claude_target_ignores_a_claude_folder_outside_the_repository",
        "test_disabled_claude_target_still_rejects_unsafe_lexical_directories",
        "test_sync_skips_skill_source_symlinks_that_leave_the_repository",
        "test_sync_skips_skill_source_symlinks_into_git_metadata",
        "test_in_repository_skill_source_symlinks_still_sync",
        "test_sync_refuses_generated_file_symlinks_that_leave_the_repository",
        "test_malformed_manifest_shapes_do_not_crash_sync",
        "test_in_repository_directory_symlinks_still_sync",
        "test_sync_removes_stale_regular_files_and_in_repository_symlinks",
        "test_unusable_claude_directories_do_not_traceback",
        "test_crafted_adapter_json_reports_without_tracebacks",
        "test_files_under_dot_cursor_are_not_checked_as_documentation",
    )
    test_ids = [f"tools.tests.test_tools.AdapterTests.{test}" for test in tests]
    result = py(project, "-m", "unittest", *test_ids, "-q")
    assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
    assert "Ran 20 tests" in result.stderr, result.stderr[-1000:]


EVAL_TESTS = Path("tools") / "tests" / "test_eval_harness.py"


def test_lean_project_carries_no_eval_harness_tests(tmp_path):
    assert (ROOT_TOOL_TESTS / "test_eval_harness.py").is_file(), "the moved split file must exist"
    lean = generate(tmp_path / "lean", profile="lean")
    assert not (lean / "tools" / "tests").exists(), "a generated project must not ship tool tests"
    install_tool_tests(lean)
    assert not (lean / EVAL_TESTS).exists(), "a lean project must not copy the eval-harness tests"
    assert not (lean / "tools/eval_harness.py").exists(), "a lean project must not carry the eval harness"
    assert "eval_harness.py" not in (lean / "justfile").read_text(encoding="utf-8"), "the eval recipe leaked"
    assert "eval_harness.py" not in (lean / "docs/dev/reference/commands.md").read_text(encoding="utf-8"), \
        "the command reference leaked the eval tool"
    assert "eval_harness.py" not in (lean / "tools/README.md").read_text(encoding="utf-8"), \
        "the tools README leaked the eval tool"
    tools_text = (lean / "tools/tests/test_tools.py").read_text(encoding="utf-8")
    assert "class EvalHarnessTests" not in tools_text, "the eval-harness tests leaked into test_tools.py"
    tools = suite_size(lean, "test_tools.py")
    assert tools > 0
    assert suite_size(lean) == tools, "a lean project must discover exactly the tools tests"


def test_full_project_keeps_the_same_eval_harness_tests(full, tmp_path):
    project = shutil.copytree(full, tmp_path / "full")
    assert not (project / "tools" / "tests").exists(), "a generated project must not ship tool tests"
    install_tool_tests(project)
    assert (project / EVAL_TESTS).is_file(), "a full project keeps the eval-harness tests"
    assert (project / "tools/eval_harness.py").is_file(), "a full project keeps the harness itself"
    assert "eval_harness.py" in (project / "justfile").read_text(encoding="utf-8"), "the full project keeps the recipe"
    tools = suite_size(project, "test_tools.py")
    evals = suite_size(project, "test_eval_harness.py")
    assert tools > 0 and evals > 0
    assert suite_size(project) == tools + evals, "discovery must find the tools tests and the evals tests, and nothing else"


def test_just_interpolations_survive_jinja_rendering(full, tmp_path):
    # justfile.jinja must escape just's own {{...}} tokens with {% raw %}; otherwise Copier
    # silently drops every recipe argument. Check both a full and a lean project.
    tokens = ("{{args}}", "{{name}}", "{{title}}", "{{type}}")
    full_just = (full / "justfile").read_text(encoding="utf-8")
    for token in tokens:
        assert token in full_just, f"{token} was consumed by Jinja in the full project"
    lean = generate(tmp_path / "lean", profile="lean")
    lean_just = (lean / "justfile").read_text(encoding="utf-8")
    for token in tokens:
        assert token in lean_just, f"{token} was consumed by Jinja in the lean project"
    assert "eval_harness.py" not in lean_just


def test_eval_harness_tests_run_as_a_module_from_the_project_root(full, tmp_path):
    # One case is enough to prove the module entrypoint still imports; use a private project so
    # the shared `full` fixture stays unmodified for other tests.
    p = shutil.copytree(full, tmp_path / "p")
    install_tool_tests(p)
    r = py(p, "-m", "unittest", "tools.tests.test_eval_harness",
           "-k", "test_eval_harness_fails_closed_on_unknown_task", "-q")
    assert r.returncode == 0, r.stderr[-3000:]
    assert "Ran 1 test" in r.stderr, r.stderr[-1000:]


def test_cutting_evals_removes_the_eval_harness_tests(full, tmp_path):
    p = shutil.copytree(full, tmp_path / "p")
    r = py(p, "tools/remove_module.py", "evals", "--apply")
    assert r.returncode == 0, r.stdout + r.stderr
    assert not (p / "tools/eval_harness.py").exists(), "cutting evals must remove the harness itself"
    assert not (p / "agents" / "evals").exists()
    assert "eval_harness.py" not in (p / "justfile").read_text(encoding="utf-8"), "the eval recipe survived the cut"
    assert "eval_harness.py" not in (p / "docs/dev/reference/commands.md").read_text(encoding="utf-8"), \
        "the command reference survived the cut"
    assert "eval_harness.py" not in (p / "tools/README.md").read_text(encoding="utf-8"), \
        "the tools README survived the cut"
    assert py(p, "tools/check.py", "--strict").returncode == 0
    install_tool_tests(p)  # after the cut, only the tools tests are copied in
    assert not (p / EVAL_TESTS).exists(), "a project without evals must not copy the eval tests"
    tools_text = (p / "tools/tests/test_tools.py").read_text(encoding="utf-8")
    assert "class EvalHarnessTests" not in tools_text, "cutting evals must not leave its tests in test_tools.py"
    tools = suite_size(p, "test_tools.py")
    assert tools > 0
    assert suite_size(p) == tools, "after cutting evals, discovery must find only the tools tests"


def test_cut_records_choice_in_an_evals_only_project(tmp_path):
    """Cutting the only installed module must record an explicit empty list."""
    data = tmp_path / "answers.yml"
    data.write_text("custom_modules: [evals]\n")
    p = generate(tmp_path / "p", TEMPLATE, "--data-file", str(data), profile="custom")
    assert (p / "agents" / "evals").is_dir() and not (p / ".github").exists()
    assert py(p, "tools/check.py", "--strict").returncode == 0
    install_tool_tests(p)
    r = py(p, "-m", "unittest", "tools.tests.test_tools.ModuleTests.test_cut_records_choice_in_copier_answers", "-q")
    assert r.returncode == 0, r.stderr[-3000:]
    assert "Ran 1 test" in r.stderr and r.stderr.rstrip().endswith("OK"), r.stderr[-1000:]


def test_evals_module_paths_and_excludes_agree():
    modules = json.loads((TEMPLATE / "template" / "tools" / "modules.json").read_text(encoding="utf-8"))["modules"]
    paths = set(modules["evals"]["paths"])
    assert "tools/eval_harness.py" in paths, "the harness must be an evals module path"
    assert str(EVAL_TESTS).replace("\\", "/") not in paths, "tool tests no longer ship as a module path"
    excludes = [line for line in (TEMPLATE / "copier.yml").read_text(encoding="utf-8").splitlines()
                if "enabled_modules" in line and "evals" in line]
    assert len(excludes) == len(paths), (excludes, paths)
    joined = "\n".join(excludes)
    for path in paths:
        needle = "%}/" + path + "{% endif %}"
        assert needle in joined, f"no _exclude line for evals path {path}"


def git(cwd: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(cwd), "-c", "user.email=t@t", "-c", "user.name=t", *args],
                       capture_output=True, text=True)
    assert r.returncode == 0, f"git {args}: {r.stderr}"
    return r.stdout


MERGE_POLICY_SOURCES = ("copier.yml", "template/AGENTS.md.jinja", "template/agents/roles/orchestrator/ROLE.md.jinja",
                        "template/.github/rulesets/protect-default-branch.json.jinja")


def predate_the_merge_policy_question(tpl: Path) -> None:
    """Turn a copy of the template into one from before `merge_policy`: no question, and the owner-grant text that
    projects from v0.1.x carry. An update from it to the current template adds the question."""
    config = tpl / "copier.yml"
    text = config.read_text(encoding="utf-8")
    without = re.sub(r"^merge_policy:\n(?:[ \t]+.*\n)*", "", text, flags=re.M)
    assert without != text and "merge_policy" not in without, "the question block was not found in copier.yml"
    config.write_text(without, encoding="utf-8")
    for rel in MERGE_POLICY_SOURCES[1:]:
        path = tpl / rel
        old = path.read_text(encoding="utf-8")
        new = old.replace("merge_policy == 'agent'", "false").replace("{{ merge_policy }}", "owner")
        assert new != old and "merge_policy" not in new, f"{rel} does not read the policy the way this test expects"
        path.write_text(new, encoding="utf-8")


def test_copier_update_merges_improvements_and_respects_cuts(tmp_path):
    # 1. a throwaway git copy of the template at v0.1.0, as it was before the merge policy question existed
    tpl = tmp_path / "tpl"
    shutil.copytree(TEMPLATE, tpl, ignore=shutil.ignore_patterns(".git", "__pycache__", "tests", "*.pyc", ".pytest_cache"))
    predate_the_merge_policy_question(tpl)
    git(tpl, "init", "-q")
    git(tpl, "add", "-A")
    git(tpl, "commit", "-qm", "v1")
    git(tpl, "tag", "v0.1.0")

    # 2. generate a project, commit it, make a local edit and cut a module
    proj = generate(tmp_path / "proj", tpl, "--vcs-ref", "v0.1.0", profile="full")
    git(proj, "init", "-q")
    git(proj, "add", "-A")
    git(proj, "commit", "-qm", "init")
    note = proj / "docs/dev/reference/naming-conventions.md"
    note.write_text(note.read_text() + "\nLocal convention: tabs are banned.\n")
    git(proj, "commit", "-qam", "local edit")
    r = py(proj, "tools/remove_module.py", "evals", "--apply")
    assert r.returncode == 0, r.stdout + r.stderr
    git(proj, "add", "-A")
    git(proj, "commit", "-qm", "cut evals")
    assert "profile: custom" in (proj / ".copier-answers.yml").read_text()
    assert "merge_policy" not in (proj / ".copier-answers.yml").read_text(), "v0.1.0 has no merge_policy question"
    assert _rule8(proj).startswith("8. Merge policy `owner`"), "a project from before the question has the owner-grant rule"

    # 3. the template improves: the current template adds the merge policy question, a new how-to, a new
    #    glossary row, and a changed module file
    for rel in MERGE_POLICY_SOURCES:
        shutil.copyfile(TEMPLATE / rel, tpl / rel)
    (tpl / "template/docs/dev/how-to/new-guide.md").write_text(
        "---\ntitle: A new guide\ntype: how-to\nstatus: active\nsummary: Added in template v0.2.0.\n---\n# A new guide\n")
    g = tpl / "template/docs/dev/reference/glossary.md"
    g.write_text(g.read_text() + "| **Zebra** | A new term added upstream |\n")
    ev = tpl / "template/agents/evals/README.md"
    ev.write_text(ev.read_text() + "\nUpstream change to the evals module.\n")
    git(tpl, "add", "-A")
    git(tpl, "commit", "-qm", "v2")
    git(tpl, "tag", "v0.2.0")

    # 4. update the project
    r = copier("update", "--defaults", "--trust", "-q", "--vcs-ref", "v0.2.0", cwd=proj)
    assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
    assert "_commit: v0.2.0" in (proj / ".copier-answers.yml").read_text()
    assert (proj / "docs/dev/how-to/new-guide.md").exists(), "template improvement not delivered"
    assert "Zebra" in (proj / "docs/dev/reference/glossary.md").read_text()
    assert "tabs are banned" in note.read_text(), "local edit was lost"
    assert not (proj / "agents/evals").exists(), "cut module was resurrected by the update"
    assert "new-guide.md" in (proj / "docs/INDEX.md").read_text(), "tasks did not regenerate the index"
    assert_no_conflict_markers(proj)
    r = py(proj, "tools/check.py", "--strict")
    assert r.returncode == 0, r.stdout
    # the update asked the new question and took its owner-grant default, and the files that follow the policy changed with it
    assert "merge_policy: owner" in (proj / ".copier-answers.yml").read_text(), "an update must record the default"
    assert _rule8(proj).startswith("8. Merge policy `owner`"), _rule8(proj)
    assert _status_contexts(proj) == ["check"]

    # 5. the documented way to opt into agent merges later: update again with --data, no ref (the latest tag is the same)
    git(proj, "add", "-A")
    git(proj, "commit", "-qm", "update to v0.2.0")
    r = copier("update", "--defaults", "--trust", "-q", "--data", "merge_policy=agent", cwd=proj)
    assert r.returncode == 0, f"{r.stdout}\n{r.stderr}"
    assert "merge_policy: agent" in (proj / ".copier-answers.yml").read_text()
    assert _rule8(proj).startswith("8. Merge policy `agent`"), _rule8(proj)
    assert _status_contexts(proj) == ["check", "agent-review"]
    assert "agent-review" in (proj / "agents/roles/orchestrator/ROLE.md").read_text(encoding="utf-8")
    assert "tabs are banned" in note.read_text(), "local edit was lost"
    assert not (proj / "agents/evals").exists(), "cut module was resurrected by the update"
    assert_no_conflict_markers(proj)
    r = py(proj, "tools/check.py", "--strict")
    assert r.returncode == 0, r.stdout


def assert_no_conflict_markers(project: Path) -> None:
    marker = re.compile(r"^(<<<<<<< |>>>>>>> |=======$)", re.M)  # real markers start a line; docs may mention them
    conflicts = [p for p in project.rglob("*") if p.is_file() and ".git" not in p.parts
                 and marker.search(p.read_text(encoding="utf-8", errors="ignore"))]
    assert not conflicts, conflicts


def test_front_matter_parser_agrees_with_a_real_yaml_parser(full):
    """Our stdlib parser must accept exactly what PyYAML accepts, with the same values, so files
    that pass tools/check.py also render on GitHub and open in other tools. Only files under
    `agents/skills/` get the one-level `metadata:` map keys; charters stay strict."""
    yaml = pytest.importorskip("yaml")
    import datetime
    previous_bytecode_setting = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(full / "tools"))
    try:
        import _lib
        def norm(v):
            if isinstance(v, datetime.date):
                return v.isoformat()
            return [norm(x) for x in v] if isinstance(v, list) else v
        problems, checked = [], 0
        for p in full.rglob("*.md"):
            if ".git" in p.parts or ".claude" in p.parts:
                continue  # generated adapter copies; their sources are checked here and by sync_agents --check
            text = p.read_text(encoding="utf-8")
            m = _lib.FM_RE.match(text)
            if not m:
                continue
            checked += 1
            rel = p.relative_to(full).as_posix()
            try:
                real = {k: norm(v) for k, v in (yaml.safe_load(m.group(1)) or {}).items()}
                map_keys = _lib.SKILL_MAP_KEYS if rel.startswith("agents/skills/") else ()
                mine, _ = _lib.parse_front_matter(text, map_keys)
            except Exception as e:  # either parser rejecting is a defect in a shipped file
                problems.append(f"{rel}: {type(e).__name__}: {e}")
                continue
            for k in set(real) | set(mine):
                a, b = real.get(k), mine.get(k)
                if a != b and not (a in (None, "") and b in (None, "")):
                    problems.append(f"{rel}: key {k}: PyYAML={a!r} ours={b!r}")
        assert checked > 50, "suspiciously few front-matter blocks checked"
        assert not problems, "\n".join(problems)
    finally:
        sys.path.remove(str(full / "tools"))
        sys.modules.pop("_lib", None)
        sys.dont_write_bytecode = previous_bytecode_setting


def test_copy_without_trust_fails_with_a_clear_message(tmp_path):
    r = copier("copy", "--defaults", "-q", "--data", "project_name=X", str(TEMPLATE), str(tmp_path / "p"))
    assert r.returncode != 0
    assert "--trust" in (r.stdout + r.stderr)
    assert not (tmp_path / "p" / "AGENTS.md").exists()


def test_template_has_no_stray_artifacts():
    stray = [p for p in (TEMPLATE / "template").rglob("*") if p.name in ("__pycache__", ".DS_Store") or p.suffix == ".pyc"]
    assert not stray
    empty = [p for p in (TEMPLATE / "template").rglob("*") if p.is_dir() and not any(p.iterdir())]
    assert not empty, f"empty dirs are not tracked by git and will vanish: {empty}"


@pytest.mark.parametrize("profile,layout", [("lean", "minimal"), ("full", "workspace")])
def test_pre_commit_hook_ships_in_every_profile_executable_and_never_switched_on(tmp_path, profile, layout):
    p = generate(tmp_path / "p", profile=profile, layout=layout)
    hook = p / ".githooks" / "pre-commit"
    assert hook.is_file() and os.access(hook, os.X_OK), "the hook must ship with its executable bit"
    assert hook.read_text().startswith("#!/bin/sh\n")
    assert "hooks:\n    git config core.hooksPath .githooks" in (p / "justfile").read_text()
    git(p, "init", "-q")
    r = subprocess.run(["git", "-C", str(p), "config", "--local", "--get", "core.hooksPath"], capture_output=True, text=True)
    assert r.stdout.strip() == "", "the template must not turn the hook on by itself"
    assert py(p, "tools/check.py", "--strict").returncode == 0


def test_only_the_claude_adapter_is_shipped(full):
    for rel in ("AGENTS.md.jinja", "agents/AGENTS.md"):
        text = (TEMPLATE / "template" / rel).read_text(encoding="utf-8")
        for token in (".claude/", "CLAUDE.md"):
            assert token in text, f"{rel} does not mention {token}"
    targets = json.loads((full / "agents" / "adapters" / "targets.json").read_text(encoding="utf-8"))
    assert set(targets) == {"claude"}
    assert targets["claude"]["enabled"] is True
    assert not (full / ".cursor").exists()
    assert not (full / ".github" / "copilot-instructions.md").exists()
    assert not (full / ".gemini").exists()


# --- the security policy a project starts with --------------------------------------------------------------------------

def test_shipped_security_policy_works_out_of_the_box_but_stays_flagged_until_finished(full, tmp_path):
    text = (full / "SECURITY.md").read_text(encoding="utf-8")
    lowered = text.lower()
    assert "do not open a public issue" in lowered
    assert "private vulnerability reporting" in lowered and "report a vulnerability" in lowered
    assert "public" in lowered and "settings" in lowered, "say it is for public repositories and the owner switches it on"
    assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text), "an invented address would be published by mistake"
    assert not re.search(r"\b\d+\s*(hours?|days?|weeks?)\b", lowered), "the template must not promise a response time"
    for heading in ("## Reporting a vulnerability", "## Supported versions", "## What to expect"):
        assert heading in text, heading
    assert re.search(r"\bTODO\b", text) and "<fill" in text, "an unfilled policy must stay listed by check.py --stubs"
    assert "SECURITY.md" in py(full, "tools/check.py", "--stubs").stdout
    done = tmp_path / "done"
    shutil.copytree(full, done, symlinks=True)
    finished = re.sub(r"(?m)^TODO:.*\n\n", "", text).replace("<fill: a contact address or private channel>", "the maintainers' private channel")
    (done / "SECURITY.md").write_text(finished, encoding="utf-8")
    assert "SECURITY.md" not in py(done, "tools/check.py", "--stubs").stdout, "filling the two markers must clear the flag"


# --- template update notifier (tools/template_status.py + .github/workflows/template-update.yml) ---------------------
def test_template_update_workflow_is_weekly_and_can_only_open_an_issue():
    yaml = pytest.importorskip("yaml")
    path = TEMPLATE / "template" / ".github" / "workflows" / "template-update.yml"
    text = path.read_text(encoding="utf-8")
    wf = yaml.safe_load(text)
    triggers = wf.get("on", wf.get(True))  # PyYAML reads the bare key `on` as True
    assert set(triggers) == {"schedule", "workflow_dispatch"}, "no push or pull_request trigger: it must not run on code"
    assert re.fullmatch(r"\d+ \d+ \* \* \d", triggers["schedule"][0]["cron"]), "weekly, at an off-peak minute"
    assert wf["permissions"] == {"contents": "read"}
    (job,) = wf["jobs"].values()
    assert job["permissions"] == {"contents": "read", "issues": "write"}, "an issue is the only write it may do"
    assert 0 < job["timeout-minutes"] <= 15
    checkout = next(s for s in job["steps"] if str(s.get("uses", "")).startswith("actions/checkout@"))
    assert checkout["with"].get("persist-credentials") is False
    assert not re.search(r"gh pr |git push|git commit|pull-requests:|pip install|pipx ", text), "the notifier may only open an update issue"
    assert "python3 tools/template_status.py --check" in text and "gh issue create" in text
    assert "gh issue list --label template-update --state open" in text, "dedupe by the label, not one issue per version"
    assert not _ADR_CITATION.search(text), "do not cite a numbered decision record a behind project may lack"
    assert "github.event" not in text, "no event data reaches the shell"
    assert ".github/workflows/template-update.yml" in json.loads(
        (TEMPLATE / "template" / "tools" / "modules.json").read_text(encoding="utf-8"))["modules"]["github"]["paths"]


def test_template_status_is_documented_where_every_tool_is(full):
    assert "template_status.py" in (full / "tools" / "README.md").read_text(encoding="utf-8")
    commands = (full / "docs/dev/reference/commands.md").read_text(encoding="utf-8")
    assert "`template_status.py" in commands and "tools/template_status.py" in commands.split("related_code:")[1].split("\n")[0]
    assert "template_status.py" in (full / "docs/dev/how-to/update-from-template.md").read_text(encoding="utf-8")
    r = py(full, "tools/template_status.py", "--check")  # a fresh local-source project: nothing to compare, never an error
    assert r.returncode == 0, r.stdout + r.stderr


# --- settings as code: repository rulesets and the how-to that goes with them --------------------------------------
RULESET_KEYS = {"name", "target", "enforcement", "conditions", "rules", "bypass_actors"}  # what GitHub's importer reads
PULL_REQUEST_PARAMS = {  # the parameters of a live ruleset's `pull_request` rule (read from the API, 2026-11-12)
    "required_approving_review_count", "dismiss_stale_reviews_on_push", "required_reviewers", "require_code_owner_review",
    "dismissal_restriction", "require_last_push_approval", "required_review_thread_resolution",
    "require_extra_approval_for_unattributed_changes", "allowed_merge_methods",
}
HOW_TO = "docs/dev/how-to/protect-the-repo.md"


def _ruleset(project: Path, name: str) -> dict:
    return json.loads((project / ".github" / "rulesets" / f"{name}.json").read_text(encoding="utf-8"))


def _status_contexts(project: Path) -> list[str]:
    """The status checks the generated default-branch ruleset requires."""
    rules = {r["type"]: r.get("parameters", {}) for r in _ruleset(project, "protect-default-branch")["rules"]}
    return [c["context"] for c in rules["required_status_checks"]["required_status_checks"]]


def test_shipped_rulesets_are_well_formed_json(full, full_owner):
    # Shape only: GitHub's import is the owner's dry run, not a test here. The default-branch file is a template
    # file: it must be valid JSON for both merge policies.
    for project in (full, full_owner):
        files = sorted((project / ".github" / "rulesets").glob("*.json"))
        assert [f.stem for f in files] == ["protect-default-branch", "protect-release-tags"]
        for f in files:
            data = json.loads(f.read_text(encoding="utf-8"))
            assert set(data) == RULESET_KEYS, f"{f.name}: {set(data) ^ RULESET_KEYS}"
            assert data["name"] == f.stem and data["enforcement"] == "active"
            assert data["bypass_actors"] == [], "no hidden bypass: the owner who needs one adds it knowingly"
            assert {r["type"] for r in data["rules"]} <= {"deletion", "non_fast_forward", "update", "pull_request", "required_status_checks"}
            assert len({r["type"] for r in data["rules"]}) == len(data["rules"]), "a rule type may appear only once"


@pytest.mark.parametrize("policy", ["agent", "owner"])
def test_default_branch_ruleset_works_for_a_solo_owner_and_requires_the_ci_job(full, full_owner, policy):
    rs = _ruleset({"agent": full, "owner": full_owner}[policy], "protect-default-branch")
    assert rs["target"] == "branch" and rs["conditions"]["ref_name"]["include"] == ["~DEFAULT_BRANCH"]
    rules = {r["type"]: r.get("parameters", {}) for r in rs["rules"]}
    assert {"deletion", "non_fast_forward", "pull_request", "required_status_checks"} == set(rules)
    pr = rules["pull_request"]
    assert set(pr) <= PULL_REQUEST_PARAMS, set(pr) - PULL_REQUEST_PARAMS
    assert pr["required_approving_review_count"] == 0, "1 approval deadlocks a repository with one human"
    assert pr["allowed_merge_methods"] == ["merge"] and pr["dismiss_stale_reviews_on_push"] is True
    assert pr["require_extra_approval_for_unattributed_changes"] is False, \
        "GitHub defaults this to true, which would make a team's automated PR need an extra review"
    contexts = [c["context"] for c in rules["required_status_checks"]["required_status_checks"]]
    yaml = pytest.importorskip("yaml")
    jobs = yaml.safe_load((TEMPLATE / "template" / ".github" / "workflows" / "check.yml").read_text(encoding="utf-8"))["jobs"]
    # GitHub reports a job's `name` when set, otherwise its id, as the required status context. Under the agent
    # policy the reviewer's commit status `agent-review` is required beside it; no workflow job posts it.
    assert contexts == (["check", "agent-review"] if policy == "agent" else ["check"])
    assert contexts[0] in jobs and "agent-review" not in jobs
    assert jobs[contexts[0]].get("name", contexts[0]) == contexts[0], "rename the context when the job display name changes"


def test_release_tag_ruleset_makes_published_tags_permanent(full):
    rs = _ruleset(full, "protect-release-tags")
    assert rs["target"] == "tag" and rs["conditions"]["ref_name"]["include"] == ["refs/tags/v*"]
    assert {r["type"] for r in rs["rules"]} == {"update", "deletion", "non_fast_forward"}


def test_github_module_owns_the_rulesets_and_the_how_to(full):
    modules = json.loads((TEMPLATE / "template" / "tools" / "modules.json").read_text(encoding="utf-8"))
    github = modules["modules"]["github"]
    assert ".github/rulesets" in github["paths"] and HOW_TO in github["paths"]
    assert "ruleset" in github["removal_notes"].lower(), "cutting the module removes the rulesets too; say so"
    repo_map = (full / "docs/dev/reference/repo-map.md").read_text(encoding="utf-8")
    assert "rulesets" in repo_map.lower(), "the generated repo map must describe the module as it is now"


def test_cutting_the_github_module_leaves_neither_rulesets_nor_how_to(full, tmp_path):
    assert (full / ".github/rulesets/protect-default-branch.json").is_file() and (full / HOW_TO).is_file()
    lean = generate(tmp_path / "lean", profile="lean")
    assert not (lean / ".github").exists() and not (lean / HOW_TO).exists()
    assert py(lean, "tools/check.py", "--strict").returncode == 0


def test_the_how_to_names_every_setting_a_file_cannot_set(full):
    text = (full / HOW_TO).read_text(encoding="utf-8")
    lowered = text.lower()
    for topic in ("Import a ruleset", "secret scanning", "push protection", "private vulnerability reporting", "Dependabot",
                  "code scanning", "Workflow permissions", "release immutability"):
        assert topic.lower() in lowered, topic
    for fact in ("not enabled by default", "public repositories", "read repository contents and packages permissions",
                 "merge commits", "scratch repository"):
        assert fact in lowered, fact
    assert "protect-default-branch.json" in text and "protect-release-tags.json" in text


# --- the merge policy question: `owner` (default) or `agent` ---------------------------------------------------------
POLICY_FILES = {  # the only files that may differ between two projects that differ in `merge_policy` alone
    "AGENTS.md", ".copier-answers.yml", "agents/roles/orchestrator/ROLE.md", ".claude/agents/orchestrator.md",
    "agents/adapters/manifest.json", ".github/rulesets/protect-default-branch.json",
}


def _rule8(project: Path) -> str:
    lines = [ln for ln in (project / "AGENTS.md").read_text(encoding="utf-8").splitlines() if ln.startswith("8. ")]
    assert len(lines) == 1, f"AGENTS.md must hold exactly one rule 8: {lines}"
    return lines[0]


def test_merge_policy_is_a_question_that_defaults_to_owner(default_project):
    yaml = pytest.importorskip("yaml")
    question = yaml.safe_load((TEMPLATE / "copier.yml").read_text(encoding="utf-8"))["merge_policy"]
    assert question["type"] == "str" and question["default"] == "owner"
    assert list(question["choices"].values()) == ["agent", "owner"]
    assert "merge_policy: owner" in _answers(default_project), "the default is recorded in the answers file"


@pytest.mark.parametrize("policy", ["agent", "owner"])
def test_each_merge_policy_generates_a_healthy_project(full, full_owner, policy):
    project = {"agent": full, "owner": full_owner}[policy]
    assert f"merge_policy: {policy}" in _answers(project)
    for args in (("tools/check.py", "--strict"), ("tools/sync_indexes.py", "--check"), ("tools/sync_agents.py", "--check")):
        r = py(project, *args)
        assert r.returncode == 0, f"{policy}: {' '.join(args)}\n{r.stdout}{r.stderr}"
    assert_no_template_syntax(project)


def test_the_rendered_files_carry_the_chosen_policy(full, full_owner):
    agent, owner = _rule8(full), _rule8(full_owner)
    assert agent.startswith("8. Merge policy `agent`") and "`agent-review`" in agent
    assert "docs/dev/explanation/merge-policy.md" in agent and "agents/skills/merge-work/SKILL.md" in agent
    assert owner.startswith("8. Merge policy `owner`") and "owner's own grant" in owner
    assert "agent-review" not in owner and "agents/skills/merge-work/SKILL.md" in owner
    assert "docs/dev/explanation/merge-policy.md" in owner, "both policies link the page that says how to change it"
    for project, policy, other in ((full, "agent", "owner"), (full_owner, "owner", "agent")):
        charter = (project / "agents/roles/orchestrator/ROLE.md").read_text(encoding="utf-8")
        for phrase in (f"merge outside this project's `{policy}` merge policy",
                       f"merge under this project's `{policy}` policy",
                       f"under this project's merge policy, `{policy}`"):
            assert phrase in charter, f"{policy}: {phrase!r}"
        assert f"`{other}`" not in charter, f"{policy}: the charter names the other policy"
        assert "agent-review" in charter or policy == "owner"
    # the claude copy of the charter is generated from it, so the policy reaches the subagent too
    assert "`agent` merge policy" in (full / ".claude/agents/orchestrator.md").read_text(encoding="utf-8")
    assert "`owner` merge policy" in (full_owner / ".claude/agents/orchestrator.md").read_text(encoding="utf-8")


def test_the_merge_skills_stay_policy_neutral_text_for_both_policies(full, full_owner):
    # merge-work and orchestrate-work are plain files, so a skill installed on its own still works
    for rel in ("agents/skills/merge-work/SKILL.md", "agents/skills/merge-work/references/github.md",
                "agents/skills/orchestrate-work/SKILL.md"):
        assert (full / rel).read_bytes() == (full_owner / rel).read_bytes(), rel
        assert not (TEMPLATE / "template" / (rel + ".jinja")).exists(), f"{rel} must not become a template"
    skill = (full / "agents/skills/merge-work/SKILL.md").read_text(encoding="utf-8")
    for needle in ("`AGENTS.md` rule 8", "`agent`", "`owner`", "agent-review", "never by you",
                   "A pull request from a fork is never eligible", "(required at Tier 1 and 2)", "pinned to the head"):
        assert needle in skill, needle
    # not user-invoked: an orchestrator subagent must be able to start it, and its own steps are the gate
    assert "metadata:\n  requires: work-tracker\n" in skill and "invocation" not in skill.split("\n---\n", 1)[0]


def test_the_two_policies_differ_only_in_the_files_that_carry_the_policy(full, full_owner):
    before, after = tree(full), tree(full_owner)
    differing = {path for path in before.keys() | after.keys() if before.get(path) != after.get(path)}
    assert differing == POLICY_FILES, differing ^ POLICY_FILES


def test_the_merge_policy_page_states_the_risk_of_the_default_and_how_to_change_it(full, full_owner):
    for project in (full, full_owner):
        text = (project / "docs/dev/explanation/merge-policy.md").read_text(encoding="utf-8")
        lowered = text.lower()
        for fact in ("no human reads each change", "cannot tell a reviewer from the builder", "from a fork is never eligible",
                     "revert", "production secrets", "production or secrets", "keep `owner` when",
                     "--data merge_policy=agent",
                     "not reliable across versions"):
            assert fact in lowered, fact
    how_to = (full / HOW_TO).read_text(encoding="utf-8")
    assert "`agent-review`" in how_to and "GitHub cannot prove who posted" in how_to
    assert "--data merge_policy=owner" in (full / "docs/dev/how-to/update-from-template.md").read_text(encoding="utf-8")


# --- shipped CI hardening (check.yml, dependabot.yml) ------------------------------------------------------------
SHIPPED_GITHUB = TEMPLATE / "template" / ".github"


def _shipped_workflow(name: str) -> dict:
    yaml = pytest.importorskip("yaml")
    data = yaml.safe_load((SHIPPED_GITHUB / "workflows" / name).read_text(encoding="utf-8"))
    data["on"] = data.pop(True, data.get("on"))  # PyYAML reads the bare key `on` as the boolean True
    return data


def test_shipped_check_workflow_is_fast_safe_and_queue_ready():
    wf = _shipped_workflow("check.yml")
    assert {"push", "pull_request", "merge_group"} <= set(wf["on"]), "merge_group lets the check run in a merge queue"
    assert wf["permissions"] == {"contents": "read"}
    group = wf["concurrency"]
    assert "pull_request.number" in group["group"] and "github.ref" in group["group"]
    assert "pull_request" in str(group["cancel-in-progress"]), "only superseded pull request runs may be cancelled"
    assert {"check", "workflow-lint"} <= set(wf["jobs"]), "the job id `check` is the status a ruleset requires"
    for name, job in wf["jobs"].items():
        assert 0 < job["timeout-minutes"] <= 30, f"{name} needs a timeout so a hung step cannot burn the runner for 6 hours"
        extra = {k: v for k, v in job.get("permissions", {}).items() if v not in ("read",)}
        assert not extra, f"{name} must not ask for more than read: {extra}"
        assert all(step.get("with", {}).get("persist-credentials") is False
                   for step in job["steps"] if str(step.get("uses", "")).startswith("actions/checkout@")), name


def test_shipped_workflow_lint_job_pins_both_linters():
    text = (SHIPPED_GITHUB / "workflows" / "check.yml").read_text(encoding="utf-8")
    job = _shipped_workflow("check.yml")["jobs"]["workflow-lint"]
    zizmor = [s for s in job["steps"] if str(s.get("uses", "")).startswith("zizmorcore/zizmor-action@")]
    assert len(zizmor) == 1 and re.fullmatch(r"zizmorcore/zizmor-action@[0-9a-f]{40}", zizmor[0]["uses"])
    assert zizmor[0]["with"]["advanced-security"] is False, "the SARIF upload needs security-events: write and GHAS"
    assert re.fullmatch(r"\d+\.\d+\.\d+", str(zizmor[0]["with"]["version"])), "pin the zizmor version too"
    assert re.search(r"^\s*sha256=[0-9a-f]{64}\s*$", text, re.M), "the actionlint download is pinned by checksum"
    assert "sha256sum -c" in text and re.search(r"^\s*version=\d+\.\d+\.\d+\s*$", text, re.M)
    assert not re.search(r"releases/latest|@main|@master", text)


def test_shipped_dependabot_waits_a_week_before_a_new_release_is_proposed():
    yaml = pytest.importorskip("yaml")
    data = yaml.safe_load((SHIPPED_GITHUB / "dependabot.yml").read_text(encoding="utf-8"))
    for entry in data["updates"]:
        assert entry["cooldown"]["default-days"] >= 7, entry["package-ecosystem"]


@pytest.mark.skipif(not shutil.which("actionlint"), reason="actionlint not installed")
def test_shipped_workflows_pass_actionlint():
    r = subprocess.run(["actionlint", "-color=false", *map(str, sorted((SHIPPED_GITHUB / "workflows").glob("*.yml")))],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.skipif(not shutil.which("zizmor"), reason="zizmor not installed")
def test_shipped_github_files_pass_zizmor_offline():
    r = subprocess.run(["zizmor", "--offline", "--no-progress", "--format=plain", str(SHIPPED_GITHUB)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


# --- issue forms and release-notes categories shipped to projects ------------------------------------------------------

def test_shipped_issue_forms_and_release_notes_belong_to_the_github_module_and_say_nothing_of_this_repo(full, tmp_path):
    import yaml

    github = json.loads((TEMPLATE / "template" / "tools" / "modules.json").read_text(encoding="utf-8"))["modules"]["github"]
    assert ".github/ISSUE_TEMPLATE" in github["paths"] and ".github/release.yml" in github["paths"]
    forms = sorted((full / ".github" / "ISSUE_TEMPLATE").glob("*"))
    assert [f.name for f in forms] == ["bug_report.yml", "feature_request.yml"], (
        "no config.yml: blank issues stay allowed, and a contact link needs a URL the template cannot know")
    for form in forms:
        text = form.read_text(encoding="utf-8")
        data = yaml.safe_load(text)
        assert data["name"] and data["description"] and data["labels"], form.name
        fields = [b for b in data["body"] if b["type"] != "markdown"]
        ids = [b["id"] for b in fields]
        assert fields and len(ids) == len(set(ids)) and all(re.fullmatch(r"[A-Za-z0-9_-]+", i) for i in ids), form.name
        assert all(b["attributes"]["label"] for b in fields), form.name
        assert any(b.get("validations", {}).get("required") for b in fields), "an empty issue helps nobody"
        assert not re.search(r"Role-Oriented-Agent-Template|workcharter|Copier|copier|The-Urcydo", text), "a generated project is not this template"
    release = yaml.safe_load((full / ".github" / "release.yml").read_text(encoding="utf-8"))["changelog"]
    assert release["exclude"]["labels"] == ["ignore-for-release"]
    categories = {c["title"]: c["labels"] for c in release["categories"]}
    assert categories["Breaking changes"] == ["breaking"] and categories["Features"] == ["enhancement"]
    assert categories["Fixes"] == ["bug"] and list(categories.values())[-1] == ["*"], "unlabelled changes still show up"
    assert "ISSUE_TEMPLATE" in github["removal_notes"] or "issue form" in github["removal_notes"].lower()
    lean = generate(tmp_path / "lean-forms", profile="lean")
    assert not (lean / ".github").exists(), "cutting the github module removes the forms and release.yml too"


# --- the template ships no decision records -----------------------------------------------------------------------

_ADR_CITATION = re.compile(r"\bADR[- ]?0\d{3}\b|decisions/\d{4}")
_ADR_CITATION_ALLOWED = {
    "template/tools/new_adr.py",              # uses ADR-0003 as accepted input syntax
    "template/docs/dev/reference/commands.md.jinja",
    "tool-tests/test_tools.py",               # root-level tool tests are not shipped
}


def test_template_ships_no_numbered_decision_record(tmp_path):
    shipped = TEMPLATE / "template" / "docs" / "decisions"
    assert not sorted(shipped.glob("[0-9][0-9][0-9][0-9]-*.md")), "a numbered decision record must not ship"
    assert (shipped / "README.md").is_file(), "new_adr.py needs the decisions folder"
    assert (TEMPLATE / "template" / "docs" / "_templates" / "adr.md").is_file(), "new_adr.py needs the template"

    p = generate(tmp_path / "p", profile="lean")
    assert sorted(x.name for x in (p / "docs" / "decisions").iterdir()) == ["README.md"]
    r = py(p, "tools/new_adr.py", "Our first decision")
    assert r.returncode == 0, r.stderr
    assert Path(r.stdout.strip()).name.startswith("0000-"), r.stdout
    assert py(p, "tools/check.py", "--strict").returncode == 0


def test_no_shipped_file_cites_a_decision_record():
    scanned = []
    hits = []
    for path in (TEMPLATE / "template").rglob("*"):
        if not path.is_file() or path.suffix not in {".md", ".py", ".jinja", ".yml", ".yaml", ".json", ".txt"}:
            continue
        rel = path.relative_to(TEMPLATE).as_posix()
        scanned.append(rel)
        if rel in _ADR_CITATION_ALLOWED:
            continue
        for match in _ADR_CITATION.finditer(path.read_text(encoding="utf-8", errors="ignore")):
            hits.append(f"{rel}: {match.group(0)}")
    assert len(scanned) > 100, f"the guard scanned only {len(scanned)} files"
    assert "template/docs/dev/how-to/add-a-role.md" in scanned, "the guard misses shipped how-tos"
    assert not hits, hits


def test_root_decision_records_have_unique_numbers_and_resolving_links():
    root = TEMPLATE / "docs" / "decisions"
    adrs = sorted(root.glob("[0-9][0-9][0-9][0-9]-*.md"))
    numbers = [p.name[:4] for p in adrs]
    assert numbers, "no decision records at the repo root"
    assert len(numbers) == len(set(numbers)), numbers
    for doc in sorted(root.glob("*.md")):
        for target in re.findall(r"\[[^\]]*\]\(([^)]+)\)", doc.read_text(encoding="utf-8")):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            rel = target.split("#", 1)[0]
            if rel:
                assert (root / rel).resolve().is_file(), f"{doc.name}: broken relative link {target}"


def _answers(project: Path) -> str:
    return (project / ".copier-answers.yml").read_text(encoding="utf-8")


def test_license_defaults_to_no_file_and_locks_the_year(default_project):
    p = default_project
    assert not (p / "LICENSE").exists()
    assert "## License" not in (p / "README.md").read_text()
    answers = _answers(p)
    assert "license: none" in answers
    assert "copyright_holder" not in answers
    assert f"copyright_year: {date.today().year}" in answers
    assert py(p, "tools/check.py", "--strict").returncode == 0
    changelog = (p / "CHANGELOG.md").read_text(encoding="utf-8")
    assert changelog == PRISTINE_CHANGELOG
    assert not re.search(r"^## \[[0-9]+\.[0-9]+", changelog, re.M), "a release heading leaked into a new project"


@pytest.mark.parametrize("choice,marker", [("mit", "MIT License"), ("apache-2.0", "Apache License")])
def test_spdx_license_is_generated_with_holder_and_year(tmp_path, choice, marker):
    p = generate(tmp_path / "p", license=choice, copyright_holder="Ada Lovelace")
    lic = (p / "LICENSE").read_text()
    assert marker in lic
    assert f"{date.today().year} Ada Lovelace" in lic
    assert "## License" in (p / "README.md").read_text()
    assert "](LICENSE)." in (p / "README.md").read_text()
    assert py(p, "tools/check.py", "--strict").returncode == 0
    changelog = (p / "CHANGELOG.md").read_text(encoding="utf-8")
    assert changelog == PRISTINE_CHANGELOG
    assert not re.search(r"^## \[[0-9]+\.[0-9]+", changelog, re.M), "a release heading leaked into a new project"
    if choice == "apache-2.0":
        license_text = (p / "LICENSE").read_text(encoding="utf-8")
        assert "END OF TERMS AND CONDITIONS" in license_text
        assert f"Copyright {date.today().year} Ada Lovelace" in license_text
        assert "Copyright [yyyy] [name of copyright owner]" not in license_text


def test_other_license_records_the_name_without_shipping_a_file(tmp_path):
    p = generate(tmp_path / "p", license="other", license_other="BSD-3-Clause")
    assert not (p / "LICENSE").exists()
    readme = (p / "README.md").read_text()
    assert "Licensed under BSD-3-Clause." in readme
    assert "Add your own `LICENSE`" in readme
    answers = _answers(p)
    assert "license_other: BSD-3-Clause" in answers
    assert "copyright_holder" not in answers
    assert py(p, "tools/check.py", "--strict").returncode == 0
    changelog = (p / "CHANGELOG.md").read_text(encoding="utf-8")
    assert changelog == PRISTINE_CHANGELOG
    assert not re.search(r"^## \[[0-9]+\.[0-9]+", changelog, re.M), "a release heading leaked into a new project"


# A generated project's changelog belongs to that project. Maintainer changelog entries and release
# headings live in this repository's release notes, not in every new project (PR #95 regression).
PRISTINE_CHANGELOG = """# Changelog

All notable changes to this project are recorded here, newest first. The orchestrator owns this file.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versioning: decide in an ADR when you first release.

## [Unreleased]

### Added
- Project created from workcharter.
"""


def test_changelog_source_is_pristine_and_copier_never_names_it():
    source = TEMPLATE / "template" / "CHANGELOG.md"
    assert source.read_text(encoding="utf-8") == PRISTINE_CHANGELOG
    assert not source.with_suffix(".md.jinja").exists()
    assert not re.search(r"CHANGELOG\.md", (TEMPLATE / "copier.yml").read_text(encoding="utf-8"), re.I)
