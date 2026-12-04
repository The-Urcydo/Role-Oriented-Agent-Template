---
title: Model mapping
type: reference
status: active
summary: The default model, effort and start method for each agent slot, described by capability, for the `advisor-partner` skill and the agents it spawns.
owner_role: advisor
---
# Model mapping

Which model each agent slot uses. Lookup order: the owner's personal `~/.agents/models.md` if it exists, otherwise this file, otherwise judge by the model tiers in `skills/advisor-partner/references/models.md`, which also gives each slot's minimum tier. This default names no model: replace the Model column with real names here, or copy this table to `~/.agents/models.md` to change models in every project. If a slot's model is below its minimum tier, use a stronger one and say so in the report.

| Slot | Model | Effort | How to start |
|---|---|---|---|
| advisor | Your vendor's strongest generally available model | high | A session of your agent tool that you start |
| sub-advisor | Your vendor's strongest generally available model | high | A subagent or separate session of your agent tool |
| orchestrator | A strong planning model from your vendor, at least medium-high | high | A subagent or separate session of your agent tool |
| builder | A capable coding model from your vendor, at least medium | high | A subagent or separate session of your agent tool |
| reviewer | A model at least as strong as the builder's | high | A subagent or separate session of your agent tool, never the builder's own session |
| cross-vendor reviewer | A model from a different vendor than the builder, at least medium | high | A subagent or separate session of your agent tool |
