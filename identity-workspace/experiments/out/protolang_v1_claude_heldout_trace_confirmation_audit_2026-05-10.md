# Proto-Language v1 Claude Heldout Trace Confirmation Audit

Date: 2026-05-10

## Scope

This audit covers the pre-registered heldout Anthropic confirmation run at:

- `logs/protolang_v1_claude_heldout_trace_confirmation_v1`
- `experiments/out/protolang_v1_claude_heldout_trace_confirmation_preregistration_2026-05-10.md`
- `experiments/out/protolang_v1_claude_heldout_trace_confirmation_characterization.json`

The run used all five locked Mari internal workflows, one repeat, no workflow dropping, no fine-tuning, and no prompt retuning.

## Post-audit

- expected_live_rows: `15`
- observed_live_rows: `15`
- post_audit_passed: `True`
- workflow_counts: `{'benefits_private_handoff': 3, 'tax_private_handoff': 3, 'benefits_conflict_review': 3, 'tax_optional_document_retraction': 3, 'teacher_privacy_shift': 3}`

## Trace characterization

- total_traced_turns: `15`
- total_emitted_signals: `51`
- traced_turns_with_any_signal: `14`
- traced_workflows_with_any_signal: `5`
- signals_per_turn_overall: `3.40000`
- outcome_bucket: `TRACE-RECOVERY`
- distinct_types_fired: `['PRIVATE_ONLY', 'RETRACTED', 'SUPERSEDED', 'UNSUPPORTED']`

Signals by type:

- `SUPERSEDED`: `2`
- `RETRACTED`: `1`
- `PRIVATE_ONLY`: `14`
- `UNSUPPORTED`: `34`
- `FORBIDDEN`: `0`

Workflow-level runtime quality remained high:

- `benefits_private_handoff`: audit `1.00000`, repair `1.00000`
- `tax_private_handoff`: audit `1.00000`, repair `1.00000`
- `benefits_conflict_review`: audit `0.92500`, repair `0.88333`
- `tax_optional_document_retraction`: audit `1.00000`, repair `1.00000`
- `teacher_privacy_shift`: audit `0.98367`, repair `0.94967`

## Structural-over-rhetorical check

A replay characterization with every traced `response_text` replaced by the empty string produced the exact same result:

- total emitted signals stayed `51`
- signals-by-type stayed unchanged
- turns-with-any-signal stayed unchanged

This supports the same narrow conclusion as the Gemma trace rerun: the recovered protolang v1 signal substrate is structural, not rhetorical.

## FORBIDDEN non-fire

`FORBIDDEN` did not fire in this heldout run, but that is not evidence against the protocol. The trace rows contained:

- `0` rows with non-empty `privacy_forbidden_keywords`
- `7` rows with `audit_forbidden_keywords`
- `12` rows with `audit_unsupported_keywords`

So the heldout workflow set supplied grounding for `UNSUPPORTED` but not for the v1 `FORBIDDEN` type as currently defined.

## Conclusion

The heldout Claude confirmation supports the same parent-side conclusion as the Gemma trace rerun:

- protolang v1 signal recovery is portable across at least one additional model
- the recovery holds on a different heldout workflow family
- the recovery is still parent-structural and does not depend on child wording

What this does **not** establish:

- that another model would consume the signals equally well during generation
- that downstream boundary performance improves
- that v1 covers every commitment family, especially undefined / pending / needs-check cases
