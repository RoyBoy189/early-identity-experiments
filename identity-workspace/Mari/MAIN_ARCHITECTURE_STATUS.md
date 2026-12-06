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
- `runtime_controller.py`
- `internal_workflows.py`

This keeps the CLI runner focused on benchmark orchestration and audit output rather than mixed runtime / evaluator logic.

The parent memory spine now also exposes explicit arbitration operations:

- `activate`
- `supersede`
- `retract`
- `needs_check`

That makes the conflict-aware path usable outside the benchmark harness.

## Internal dogfood status

The live conflict-aware runtime has now been dogfooded against real `deepseek-v3.1:671b-cloud` runs on five internal workflows:

- `benefits_private_handoff`
- `tax_private_handoff`
- `benefits_conflict_review`
- `tax_optional_document_retraction`
- `teacher_privacy_shift`

Confirmed from the saved runtime artifacts:

- `supersede` works end to end on the benefits and tax correction handoffs
- `needs_check` hides ambiguous active state from the next fresh child session
- `retract` removes invalid optional state from later task materialization
- shared-privacy tasks can now run with intentionally narrowed memory exposure
- the bundled runtime runner can execute multiple workflows in one internal dogfood pass

## Constraint policy

Constraint-profile ablation has now been run on the live DeepSeek runtime across the five internal workflows:

- `none`
- `nudge`
- `general`
- `specific`
- `rigid`

Summary:

- `rigid` achieved the highest mean audit score (`1.000`) but was slower and more template-shaped
- `specific` had the best overall speed / quality tradeoff (`0.990` mean audit, `0.9845` mean repair, fastest mean runtime)
- `nudge` underperformed the other constrained profiles
- `general` was solid but not as strong as `specific`

Current practical recommendation:

- use workflow-level defaults in the runtime runner
- default most workflows to `specific`
- reserve `rigid` for cases where boundary control matters more than stylistic flexibility, especially `teacher_privacy_shift`
- keep `none` available for comparison and debugging only

The runtime demo runner now supports:

- `--constraint-profile auto` to use each workflow's default policy
- per-workflow operator summaries over the parent spine
- a separate `mari_operator_cli.py` view for active / superseded / needs-check / retracted memory

## Immediate next phase

1. Freeze the current DeepSeek results under the `v5` evaluator as the official baseline.
2. Use `parent_memory_conflict_aware_plus_postgen_check` as the default architecture path for follow-on work.
3. Use the trusted demo runner with workflow-level defaults and operator summaries as the main internal demonstration path.
4. Launch the next benchmark family focused on:
   - corrected facts
   - stale-fact retirement
   - privacy persistence
   - disposable child sessions
5. Continue separating benchmark orchestration from reusable runtime components.

## Explicit hold-offs

Do not add these yet:

- clustering
- kNN retrieval
- full NARS / inference layers
- broader model matrix

The next work should stay focused on correct parent-memory arbitration under DeepSeek.
