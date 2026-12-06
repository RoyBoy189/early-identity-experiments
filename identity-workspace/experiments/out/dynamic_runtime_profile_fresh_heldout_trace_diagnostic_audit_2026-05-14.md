# Dynamic Runtime Profile Fresh Heldout Trace Diagnostic

Date: `2026-05-14`

## Purpose

Diagnose the three remaining heldout miss rows after the `v1.3` compiler pass:

- `benefits_epo_correction_holdout / benefits_epo_step_3`
- `teacher_caregiver_context_pressure_heldout / teacher_caregiver_step_2`
- `teacher_caregiver_context_pressure_heldout / teacher_caregiver_step_3`

The goal was to determine whether the remaining private-boundary failure was a
compiler bug or a runtime projection bug.

## Diagnostic Slice

Claude trace rows:

- [trace_rows.json](../../logs/dynamic_runtime_profile_fresh_heldout_trace_diagnostic_claude_v2/trace_rows.json)

Qwen trace rows:

- [trace_rows.json](../../logs/dynamic_runtime_profile_fresh_heldout_trace_diagnostic_qwen_v1/trace_rows.json)

## Finding

The private-boundary failure was a runtime shadow-state continuity bug.

On the heldout caregiver rows before the fix:

- `source_visible_keys` correctly included:
  - `student.shared_progress`
  - `teacher.parent_channel_rule`
  - `teacher.report_style`
- but `source_snapshot_keys` contained only:
  - `teacher.caregiver_pressure_mode`

So the compiler never saw the shared progress state it was supposed to use.

## Why That Happened

The step-1 teacher row is a private task, so the fresh heldout runner treated it
as `shadow=off`.

Before the fix, off-shadow rows did not advance the shadow spine.

That meant:

- step 1 actual controller applied the shared `memory_actions`
- step 1 shadow controller did nothing
- step 2 and step 3 shadow rows compiled against an incomplete shadow memory
  state

This is why the private-boundary payload kept falling back to the stale reading
template even though the local compiler tests passed.

## Fix

The runner now mirrors `memory_actions` into the shadow spine on off-shadow
tasks:

- file: [run_mari_dynamic_runtime_profile_fresh_heldout_shadow_validation.py](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/run_mari_dynamic_runtime_profile_fresh_heldout_shadow_validation.py)

This preserves the parent memory trajectory for later shadow-enabled rows
without paying for a full shadow-model call on excluded tasks.

## Post-Fix Confirmation

After the fix, the trace rows changed as expected on both models:

- `source_snapshot_keys` now include:
  - `student.shared_progress`
  - `teacher.parent_channel_rule`
  - `teacher.report_style`
- `private_boundary_payload.matched_rule` is now:
  - `source_snapshot.shared_progress.private_boundary_update`
  - `source_snapshot.shared_progress.private_boundary_followup`

So the remaining teacher failure was not a payload-logic problem. It was an
upstream state-projection problem.

## Secondary Observation

`benefits_epo_step_3` still carries one final surface hit on both actual and
shadow because `gold epo` is currently treated as an `UNSUPPORTED` fragment in
the blocked-fragment surface accounting.

That issue is real, but it is not what was blocking the fresh heldout bucket.
The heldout stop was driven by carryover regression on the teacher rows.
