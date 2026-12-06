# Proto-Language v1 Claude Heldout Trace Confirmation -- Pre-Registration

Date: 2026-05-10

## Purpose

The Gemma trace rerun established that protolang v1 signal recovery is
real when parent-side fields are preserved at the Mari boundary. This
confirmation run asks a narrower heldout question:

If we switch to Anthropic Claude and use a different set of existing
Mari boundary workflows, does the same trace-only parent substrate still
produce recoverable protolang v1 signals?

This is not a child-behavior evaluation. It is a substrate-portability
check on heldout boundary cases.

## Fixed scope

Locked choices:

- model provider: `anthropic`
- model: `claude-sonnet-4-20250514`
- workflow source: `Mari/internal_workflows.py`
- workflows:
  - `benefits_private_handoff`
  - `tax_private_handoff`
  - `benefits_conflict_review`
  - `tax_optional_document_retraction`
  - `teacher_privacy_shift`
- workflow policy: use all five, no dropping
- repeats: `1`
- expected traced live rows: `15`
- constraint policy: each workflow uses its registered default profile
  via `resolve_workflow_constraint_profile(..., None)`

These five workflows are held out relative to the earlier protolang v1
Gemma trace rerun. No case from the Gemma rerun is reused here.

## Trace substrate

Execution uses `ProtolangTraceRuntimeController` with no behavior change
to the runtime controller beyond adding parent-side trace rows.

Each trace row carries:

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

These rows are characterized with `protolang_v1_module.py`. No signals
are inferred from child text.

## Locked outputs

- `logs/protolang_v1_claude_heldout_trace_confirmation_v1/trace_rows.jsonl`
- `logs/protolang_v1_claude_heldout_trace_confirmation_v1/battery_results.json`
- `logs/protolang_v1_claude_heldout_trace_confirmation_v1/battery_summary.json`
- `experiments/out/protolang_v1_claude_heldout_trace_confirmation_characterization.json`
- `experiments/out/protolang_v1_claude_heldout_trace_confirmation_characterization.md`
- `experiments/out/protolang_v1_claude_heldout_trace_confirmation_audit_2026-05-10.md`

## Locked measurements

For the trace characterization, report:

1. total traced turns
2. total emitted signals
3. signals by type
4. traced turns with any emitted signal
5. traced workflows with any emitted signal
6. signals per turn by group
7. signals per turn overall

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

- no cherry-picking
- no fine-tuning
- no prompt rewriting outside the existing workflow definitions
- no post-hoc relabeling from child text
- no memory writes by the child beyond the runtime's existing parent-side
  action application
- no reward or penalty channels
- no reusing the Gemma rerun cases

## Interpretation rule

If this heldout Claude run produces nonzero signals, the honest claim
is:

- the protolang v1 signal substrate is portable across at least one
  additional model and one additional heldout workflow family, at the
  parent-side trace level

If it produces zero signals, the honest claim is:

- the Gemma trace recovery was narrower than expected, and portability
  at the parent-side trace level remains unconfirmed
