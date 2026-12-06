# Structural Wrapper Architecture v1

This folder is the reset point for the next research branch.

The packet experiments were useful, but they pointed to a clearer diagnosis:

- the foundational theorems are about structure, alignment, factorization, and feedback
- the current packet mechanisms are mostly NLP-layer nudges
- the next branch should test parent-designed executable wrappers, not stronger prompt packets

Primary document:

- `ARCHITECTURAL_SPEC.md`

Working rule for this branch:

- stable memory is the baseline channel
- the parent may configure the child by emitting a typed wrapper specification
- the runtime enforces the wrapper mechanically
- evaluation should focus on content quality and adaptive behavior, not just format persistence

Immediate implementation target:

1. `memory_only`
2. `parent_designed_wrapper`

Anything that reduces back to "extra prompt text" should be treated as a regression to the old packet branch.

Current internal demo entrypoints:

- `python Mari\\run_conflict_aware_runtime.py --workflow all --constraint-profile auto --user-id trusted-demo`
- `python Mari\\mari_operator_cli.py --spine-path <path-to-spine.json> memory --user-id <user-id>`
- `python Mari\\run_user_ui_prototype.py`

User prototype:

- local browser UI for trusted internal testing
- workflow-backed, not generic open chat yet
- `Chat` tab for running a selected workflow
- `Workflows` tab for choosing the current Mari flow
