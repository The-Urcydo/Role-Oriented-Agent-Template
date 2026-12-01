---
title: Security docs
type: index
status: active
summary: Optional module with the threat model and security practices, used by the reviewer's security lens when reviewing changes.
owner_role: reviewer
---
# docs/security/

Module `security`. Holds the threat model and the root `SECURITY.md` vulnerability-reporting policy. The reviewer's security lens (the `review-security` skill) ships in every project: it updates the threat model here and skips that step when this module is cut.

| Page | Holds |
|---|---|
| `threat-model.md` | What is protected, who might attack it, the trust boundaries, and the mitigations |

Rules that apply everywhere, module or not: never commit secrets, never paste one into a pull request description, a memory fact or chat, and escalate immediately if one is found (`agents/protocols/escalation.md`).

Cut this module with `python3 tools/remove_module.py security`. Doing so also removes `SECURITY.md`.
