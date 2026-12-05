"""Shared installer for the repository-owned tests copied into generated projects."""

import shutil
from pathlib import Path

ROOT_TOOL_TESTS = Path(__file__).resolve().parents[1] / "tool-tests"
TOOL_TEST_FILES = {
    "test_tools.py": None,
    "test_eval_harness.py": Path("agents/evals"),
}


def install_tool_tests(project: Path) -> None:
    """Copy applicable tool-test modules into a generated project."""
    target = project / "tools" / "tests"
    target.mkdir(parents=True, exist_ok=True)
    for filename, required_directory in TOOL_TEST_FILES.items():
        if required_directory is not None and not (project / required_directory).is_dir():
            continue
        shutil.copyfile(ROOT_TOOL_TESTS / filename, target / filename)
