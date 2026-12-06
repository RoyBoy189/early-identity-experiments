# Experiments Folder Map

## Core Runtime Modules (kept top-level)

- `organism_wrapper.py`
- `rewardestimator.py`
- `cohrencething.py`
- `hybrid_policy_layer.py`

These stay at top-level so cross-experiment imports keep working.

## Experiment Families

- `anthropic/` - Anthropic uncertainty experiments + audits
- `incubation/` - A/A2/B/C incubation experiments + audits + comparisons
- `phase1/` - Phase 1 signal discovery + interruption audit
- `llm_interruption/` - token-trajectory interruption experiments + audits
- `structure_hypothesis/` - cross-artifact hypothesis tests + audit

## Other

- `docs/` - plans and notes
- `data/` - sqlite/db artifacts
- `generated_docs/`, `theorms/` - existing project subfolders
