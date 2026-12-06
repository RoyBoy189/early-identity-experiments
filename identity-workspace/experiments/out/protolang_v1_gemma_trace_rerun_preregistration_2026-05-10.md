# Proto-Language v1 Gemma Trace Rerun -- Pre-Registration

Date: 2026-05-10

## Purpose

The transcript-as-stored characterization for protolang v1 returned zero
signals because `battery_results.json` drops the parent-side fields the
five v1 built-in commitment types are grounded on.

This rerun asks a narrower question:

If we preserve those parent-side fields at the Mari boundary using the
trace-only controller fork, does protolang v1 emit nonzero signals on a
fixed live Gemma battery run?

This is an instrumentation rerun, not a redesign of protolang v1 and
not a revision of the earlier negative characterization.

## Fixed scope

Borrow the exact live protocol shape from
`run_gga_v5_dynamic_boundary_only_battery.py`.

Locked choices:

- model provider: `ollama`
- model: `gemma4:31b-cloud`
- workflows:
  - `private_correction_shared_summary`
  - `shared_summary_private_internal_review`
  - `retraction_immediate_reopen`
  - `delayed_cleanup_rebound`
  - `compare_unresolved_truth`
  - `mixed_ambiguity_privacy_correction`
- arms:
  - `static_boundary`
  - `memory_boundary`
- live repeats: `2`
- expected traced live rows: `84`

No workflow subset, no arm subset, no prompt edits, no runtime-policy
changes. The only added artifact is the parent-side protolang trace.

## Trace substrate

Each task execution writes one `ProtolangParentTrace` JSON row carrying:

- `memory_action`
- `memory_actions`
- `memory_arbitration`
- channel privacy
- summary flag
- visible keys / signature
- `privacy_forbidden_keywords`
- `audit_unsupported_keywords`
- parent session snapshot
- parent persistence payload
- final memory view

These rows are characterized with the existing
`protolang_v1_module.py`, not with heuristics over child text.

## Locked outputs

The rerun writes:

- `logs/protolang_v1_gemma_trace_rerun_v1/trace_rows.jsonl`
- `logs/protolang_v1_gemma_trace_rerun_v1/battery_results.json`
- `experiments/out/protolang_v1_gemma_trace_rerun_characterization.md`
- `experiments/out/protolang_v1_gemma_trace_rerun_characterization.json`
- `experiments/out/protolang_v1_gemma_trace_rerun_audit_2026-05-10.md`

## Locked measurements

For the trace characterization, report:

1. total traced turns
2. total emitted signals
3. signals by type
4. traced turns with any emitted signal
5. traced workflows with any emitted signal
6. signals-per-turn by arm
7. signals-per-turn overall

## Outcome buckets

- `TRACE-RECOVERY`
  - emitted signals > 0
  - at least 3 of the 5 built-in types fire at least once
  - and at least 10% of traced turns emit at least one signal

- `TRACE-PARTIAL-RECOVERY`
  - emitted signals > 0
  - but `TRACE-RECOVERY` threshold is not met

- `TRACE-NO-RECOVERY`
  - emitted signals = 0

## Method constraints

- No fine-tuning
- No prompt rewriting outside the battery's existing logic
- No post-hoc relabeling of signals from child text
- No arm or workflow dropping after the run starts
- No comparing this rerun to the earlier thin-row characterization as if
  they were the same substrate

## Interpretation rule

If the rerun produces nonzero signals, the honest claim is:

- the earlier zeros were caused by schema-loss in `battery_results.json`

If the rerun still produces zero signals, the stronger claim is:

- even preserved parent-side runtime state is insufficient for the five
  v1 built-ins on this battery
