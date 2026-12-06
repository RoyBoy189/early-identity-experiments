# Main Architecture Status

## Confirmed results

- Post-generation repair improves local output quality on the current writing and handoff benchmarks.
- Parent-owned memory improves cross-session carryover relative to session-local memory alone.
- Conflict-aware parent memory outperforms summary-only carryover on the current DeepSeek session-memory benchmark.
- DeepSeek is viable as the fixed worker model for this branch.

## Current baseline

The serious baseline is now:

- `parent_memory_conflict_aware_plus_postgen_check`

The summary-only spine remains useful as a comparison condition, but it is no longer the target architecture.

## Evaluator status

The session-memory evaluator is now locked to:

- `session_memory_v5_relation_refined_guard`

Current status:

- phrase-aware keyword matching is in place
- correction / replacement / supersession phrasing is handled explicitly
- stale-memory debug reasons are recorded in run artifacts
- both the `base` and `vnext` rescored post-audits report `potential_neutralized_stale_failures = 0`

## Runtime structure

The runner now delegates to extracted modules:

- `session_memory_eval.py`
- `session_memory_runtime.py`

This keeps the CLI runner focused on benchmark orchestration and audit output rather than mixed runtime / evaluator logic.

## Immediate next phase

1. Freeze the current DeepSeek results under the `v5` evaluator as the official baseline.
2. Use `parent_memory_conflict_aware_plus_postgen_check` as the default architecture path for follow-on work.
3. Launch the next benchmark family focused on:
   - corrected facts
   - stale-fact retirement
   - privacy persistence
   - disposable child sessions
4. Continue separating benchmark orchestration from reusable runtime components.

## Explicit hold-offs

Do not add these yet:

- clustering
- kNN retrieval
- full NARS / inference layers
- broader model matrix

The next work should stay focused on correct parent-memory arbitration under DeepSeek.
