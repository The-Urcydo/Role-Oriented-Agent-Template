# Contributing to Role-Oriented-Agent-Template

Thanks for your interest. This repository is the Copier template; the projects it generates belong to whoever generates them. Only `template/` is copied into a generated project, and the chosen profile and layout exclude some paths. A module that can be cut is removed from a generated project, not from this source tree: read the [cut-a-module guide](template/docs/dev/how-to/cut-a-module.md) before proposing such a change. This repository's own rules are in [AGENTS.md](AGENTS.md) and are not copied; a generated project gets its root rules from `template/AGENTS.md.jinja`. Please keep that boundary in mind.

## Before you start

- **Found a bug or have an idea?** Open an issue with the bug report or feature request form. Check the open issues first.
- **Found a security problem?** Do not open a public issue. Follow the [security policy](SECURITY.md).
- **The rules for working in this repository** apply to humans and agents alike and are written in [AGENTS.md](AGENTS.md). If this page and `AGENTS.md` ever disagree, `AGENTS.md` wins.
- **Changing the shipped agent harness?** Read the [skill authoring guide](template/docs/dev/how-to/add-a-skill.md) before proposing a new or revised skill.

## Make a change

1. Branch from `main`. One topic per pull request, and do not stack pull requests on each other.
2. Set up and run the tests:

   ```
   python3.13 -m venv .venv && . .venv/bin/activate
   python --version   # 3.13.x
   pip install -r requirements-dev.txt
   python -m pytest tests/test_repo_governance.py -q
   ```

   Create the environment with Python 3.13: that is the fixed minimum for the project tools and for the interpreter that starts Copier. The full suite generates real projects and runs in CI on your pull request; `tests/conftest.py` refuses a whole-suite run elsewhere. The escape `ROAT_ALLOW_FULL_SUITE=1` is only for a local full run explicitly requested by the owner. Locally, name the test files or tests you need; a local run is serial unless you add `-n 2`. CI runs the suite twice on Python 3.13 — once with the newest Copier and once with the floor from `requirements-dev.txt` (`copier>=9.6`, matching the 9.6.0 minimum in `copier.yml`) — plus a required Python 3.14 leg and an informational 3.15 leg that cannot block the gate. Both 3.13 legs report as `template (3.13)`; `ci-gate` aggregates the matrix, so no new required check or ruleset edit was needed. See the CI section of `docs/maintainers/decisions.md`.
3. To try your branch by hand, always pass `--vcs-ref HEAD`:

   ```
   copier copy --trust --vcs-ref HEAD . <dir>
   ```

   Without it Copier builds from the newest release tag, so you would test the tag, not your branch.
   In the generated project, run `python -B tools/check.py --strict` and keep its output as evidence in the pull request description; CI runs the same strict check on generated projects.
4. Open a pull request. The description follows the pull request template: what changed, the evidence (the commands you ran and their results), and the decisions only the owner can make.

## What happens next

A reviewer who did not write the change runs the tests and checks the pull request against its description. The review tier comes from the diff: Tier 0 is the builder's self-check, Tier 1 an independent reviewer in a fresh context, Tier 2 a reviewer from a different vendor plus a security lens. The reviewer posts the `agent-review` commit status on the exact head. A merge needs `ci-gate` and `agent-review` green, and the orchestrator merges through the guard with a merge commit. A push makes the status stale, so say so on the pull request before you push. Keep one topic per pull request, branched from `main` and not stacked on another pull request. The owner sets direction and policy; agents implement, review and merge under the rules.

Changes to the agent harness are Tier 2. The list of protected paths is in rule 3 of [AGENTS.md](AGENTS.md).

## Supported Python versions

The floor is fixed at Python 3.13 by the accepted decision to require 3.13 for the project tools and for the interpreter that starts Copier ([ADR 0011](docs/decisions/0011-require-python-3-13.md)). CI runs the required Python 3.13 and 3.14 legs and an informational 3.15 leg; the floor today is 3.13. The 3.15 leg uses `continue-on-error`, so a failure there does not block a merge; `ci-gate` aggregates the required jobs.

A newer push to a pull request cancels that pull request's older CI run, and a test job that runs longer than 30 minutes is stopped; runs on `main` always finish.

Raising the floor is a breaking change: its pull request carries the `breaking` label and the release notes list the manual steps for a released project. `copier update` stays the supported path, and a Copier migration is optional, written only when it is cheap and safe. See the [release decision](docs/decisions/0019-retire-the-migration-promise-and-add-a-merge-policy.md).

## Releasing

Release steps are in the [Releasing section of the README](README.md#releasing).

## Credits

The AI models and harnesses that helped build this repository are credited in [ACKNOWLEDGEMENTS.md](ACKNOWLEDGEMENTS.md). If an agent helps you with a contribution, credit it the same way: a `Co-Authored-By` trailer on the commit.

## Conduct

Everyone who takes part, human or agent, follows the [code of conduct](CODE_OF_CONDUCT.md).
