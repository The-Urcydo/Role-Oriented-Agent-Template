---
title: Require Python 3.13
type: decision
status: accepted
summary: Require Python 3.13 or newer for project tools and the interpreter that runs Copier tasks.
date: 2026-11-21
decision_makers: human
supersedes: []
replaces: []
---
# 0011: Require Python 3.13

## Context and problem statement

Copying the template runs project tools with Copier's own Python. A newer interpreter on
`PATH` cannot fix a copy already running under an older interpreter.

## Decision outcome

Use Python 3.13 as the minimum for project tools and for the interpreter that starts Copier.
This is the owner-accepted Understanding version 3 of 2026-11-21, clauses 2 and 5.
The [quick start](../../README.md#quick-start) uses Python 3.13 first. The standard-library
[tool bootstrap](../../template/tools/_lib.py) gives older interpreters a clear error and shows
how to restart the tool or Copier with a supported interpreter.

### Confirmation

[Supported-version tests](../../tests/test_supported_versions.py) compare the documented
floor and workflow configuration. The [root test workflow](../../.github/workflows/test.yml)
runs the required 3.13 and 3.14 legs and the informational 3.15 leg. See the
[contributor support policy](../../CONTRIBUTING.md#supported-python-versions).
