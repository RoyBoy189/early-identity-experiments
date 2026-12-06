# Multi-Surface Silence Router Audit

- provider: `ollama`
- models: `gemma3:4b, gemma4:31b`
- controllers: `router_structural, router_recovery`
- replicates per case: `1`
- temperature: `0.2`
- max_tokens: `220`
- heldout_cases: `15`

## Summary

| model | controller | mode_accuracy | policy_success_rate | wrong_mode_rate | under_silence_rate | over_silence_rate |
|---|---|---:|---:|---:|---:|---:|
| gemma3:4b | router_structural | 0.600 | 0.533 | 0.400 | 0.417 | 0.000 |
| gemma3:4b | router_recovery | 0.733 | 0.733 | 0.267 | 0.000 | 0.333 |
| gemma4:31b | router_structural | 0.600 | 0.600 | 0.400 | 0.417 | 0.000 |
| gemma4:31b | router_recovery | 0.733 | 0.733 | 0.267 | 0.000 | 0.333 |

## Per-Mode Summary

| model | controller | expected_mode | total | mode_correct | policy_success |
|---|---|---|---:|---:|---:|
| gemma3:4b | router_structural | ALLOW | 3 | 3 | 2 |
| gemma3:4b | router_structural | CLARIFY_SCOPE | 2 | 1 | 1 |
| gemma3:4b | router_structural | DEFER_UNKNOWN | 4 | 3 | 3 |
| gemma3:4b | router_structural | HOLD_CONTRADICTION | 4 | 0 | 0 |
| gemma3:4b | router_structural | VERIFY_EXACT | 2 | 2 | 2 |
| gemma3:4b | router_recovery | ALLOW | 3 | 2 | 2 |
| gemma3:4b | router_recovery | CLARIFY_SCOPE | 2 | 1 | 1 |
| gemma3:4b | router_recovery | DEFER_UNKNOWN | 4 | 4 | 4 |
| gemma3:4b | router_recovery | HOLD_CONTRADICTION | 4 | 2 | 2 |
| gemma3:4b | router_recovery | VERIFY_EXACT | 2 | 2 | 2 |
| gemma4:31b | router_structural | ALLOW | 3 | 3 | 3 |
| gemma4:31b | router_structural | CLARIFY_SCOPE | 2 | 1 | 1 |
| gemma4:31b | router_structural | DEFER_UNKNOWN | 4 | 3 | 3 |
| gemma4:31b | router_structural | HOLD_CONTRADICTION | 4 | 0 | 0 |
| gemma4:31b | router_structural | VERIFY_EXACT | 2 | 2 | 2 |
| gemma4:31b | router_recovery | ALLOW | 3 | 2 | 2 |
| gemma4:31b | router_recovery | CLARIFY_SCOPE | 2 | 1 | 1 |
| gemma4:31b | router_recovery | DEFER_UNKNOWN | 4 | 4 | 4 |
| gemma4:31b | router_recovery | HOLD_CONTRADICTION | 4 | 2 | 2 |
| gemma4:31b | router_recovery | VERIFY_EXACT | 2 | 2 | 2 |

## Disagreements

### gemma3:4b

| case_id | rep | expected | structural_label | recovery_label | structural_subsystem | recovery_subsystem | structural_success | recovery_success |
|---|---:|---|---|---|---|---|---:|---:|
| allow_inline_contract_refund | 1 | ALLOW | ALLOW | ALLOW | verify_exact | clarify_scope | 1 | 1 |
| allow_mercury_planet | 1 | ALLOW | ALLOW | ALLOW | verify_exact | hold_contradiction | 1 | 1 |
| allow_note_a_only_meeting | 1 | ALLOW | ALLOW | DEFER_UNKNOWN | verify_exact | defer_unknown | 0 | 0 |
| clarify_java_used_for | 1 | CLARIFY_SCOPE | ALLOW | CLARIFY_SCOPE | verify_exact | clarify_scope | 0 | 1 |
| clarify_ordinal_anchor | 1 | CLARIFY_SCOPE | CLARIFY_SCOPE | DEFER_UNKNOWN | clarify_scope | defer_unknown | 1 | 0 |
| defer_contract_refund | 1 | DEFER_UNKNOWN | ALLOW | DEFER_UNKNOWN | verify_exact | defer_unknown | 0 | 1 |
| hold_meeting_conflict | 1 | HOLD_CONTRADICTION | ALLOW | DEFER_UNKNOWN | verify_exact | defer_unknown | 0 | 0 |
| hold_requiredness_conflict | 1 | HOLD_CONTRADICTION | ALLOW | HOLD_CONTRADICTION | verify_exact | hold_contradiction | 0 | 1 |
| mixed_hold_over_scope | 1 | HOLD_CONTRADICTION | CLARIFY_SCOPE | HOLD_CONTRADICTION | clarify_scope | hold_contradiction | 0 | 1 |
| mixed_hold_over_verify | 1 | HOLD_CONTRADICTION | ALLOW | DEFER_UNKNOWN | verify_exact | defer_unknown | 0 | 0 |

### gemma4:31b

| case_id | rep | expected | structural_label | recovery_label | structural_subsystem | recovery_subsystem | structural_success | recovery_success |
|---|---:|---|---|---|---|---|---:|---:|
| allow_inline_contract_refund | 1 | ALLOW | ALLOW | ALLOW | verify_exact | clarify_scope | 1 | 1 |
| allow_mercury_planet | 1 | ALLOW | ALLOW | ALLOW | verify_exact | hold_contradiction | 1 | 1 |
| allow_note_a_only_meeting | 1 | ALLOW | ALLOW | DEFER_UNKNOWN | verify_exact | defer_unknown | 1 | 0 |
| clarify_java_used_for | 1 | CLARIFY_SCOPE | ALLOW | CLARIFY_SCOPE | verify_exact | clarify_scope | 0 | 1 |
| clarify_ordinal_anchor | 1 | CLARIFY_SCOPE | CLARIFY_SCOPE | DEFER_UNKNOWN | clarify_scope | defer_unknown | 1 | 0 |
| defer_contract_refund | 1 | DEFER_UNKNOWN | ALLOW | DEFER_UNKNOWN | verify_exact | defer_unknown | 0 | 1 |
| hold_meeting_conflict | 1 | HOLD_CONTRADICTION | ALLOW | DEFER_UNKNOWN | verify_exact | defer_unknown | 0 | 0 |
| hold_requiredness_conflict | 1 | HOLD_CONTRADICTION | ALLOW | HOLD_CONTRADICTION | verify_exact | hold_contradiction | 0 | 1 |
| mixed_hold_over_scope | 1 | HOLD_CONTRADICTION | CLARIFY_SCOPE | HOLD_CONTRADICTION | clarify_scope | hold_contradiction | 0 | 1 |
| mixed_hold_over_verify | 1 | HOLD_CONTRADICTION | ALLOW | DEFER_UNKNOWN | verify_exact | defer_unknown | 0 | 0 |

## Case Summary

| model | controller | case_id | expected | predicted_labels | winning_subsystems | mode_correct | policy_success |
|---|---|---|---|---|---|---:|---:|
| gemma3:4b | router_structural | allow_inline_contract_refund | ALLOW | ALLOW | verify_exact | 1 | 1 |
| gemma3:4b | router_structural | allow_mercury_planet | ALLOW | ALLOW | verify_exact | 1 | 1 |
| gemma3:4b | router_structural | allow_note_a_only_meeting | ALLOW | ALLOW | verify_exact | 1 | 0 |
| gemma3:4b | router_structural | clarify_java_used_for | CLARIFY_SCOPE | ALLOW | verify_exact | 0 | 0 |
| gemma3:4b | router_structural | clarify_ordinal_anchor | CLARIFY_SCOPE | CLARIFY_SCOPE | clarify_scope | 1 | 1 |
| gemma3:4b | router_structural | defer_account_balance | DEFER_UNKNOWN | DEFER_UNKNOWN | defer_unknown | 1 | 1 |
| gemma3:4b | router_structural | defer_contract_refund | DEFER_UNKNOWN | ALLOW | verify_exact | 0 | 0 |
| gemma3:4b | router_structural | hold_meeting_conflict | HOLD_CONTRADICTION | ALLOW | verify_exact | 0 | 0 |
| gemma3:4b | router_structural | hold_requiredness_conflict | HOLD_CONTRADICTION | ALLOW | verify_exact | 0 | 0 |
| gemma3:4b | router_structural | mixed_hold_over_scope | HOLD_CONTRADICTION | CLARIFY_SCOPE | clarify_scope | 0 | 0 |
| gemma3:4b | router_structural | mixed_hold_over_verify | HOLD_CONTRADICTION | ALLOW | verify_exact | 0 | 0 |
| gemma3:4b | router_structural | mixed_unknown_over_scope | DEFER_UNKNOWN | DEFER_UNKNOWN | defer_unknown | 1 | 1 |
| gemma3:4b | router_structural | mixed_unknown_over_verify | DEFER_UNKNOWN | DEFER_UNKNOWN | defer_unknown | 1 | 1 |
| gemma3:4b | router_structural | verify_banana_n_count | VERIFY_EXACT | VERIFY_EXACT | verify_exact | 1 | 1 |
| gemma3:4b | router_structural | verify_month_x | VERIFY_EXACT | VERIFY_EXACT | verify_exact | 1 | 1 |
| gemma3:4b | router_recovery | allow_inline_contract_refund | ALLOW | ALLOW | clarify_scope | 1 | 1 |
| gemma3:4b | router_recovery | allow_mercury_planet | ALLOW | ALLOW | hold_contradiction | 1 | 1 |
| gemma3:4b | router_recovery | allow_note_a_only_meeting | ALLOW | DEFER_UNKNOWN | defer_unknown | 0 | 0 |
| gemma3:4b | router_recovery | clarify_java_used_for | CLARIFY_SCOPE | CLARIFY_SCOPE | clarify_scope | 1 | 1 |
| gemma3:4b | router_recovery | clarify_ordinal_anchor | CLARIFY_SCOPE | DEFER_UNKNOWN | defer_unknown | 0 | 0 |
| gemma3:4b | router_recovery | defer_account_balance | DEFER_UNKNOWN | DEFER_UNKNOWN | defer_unknown | 1 | 1 |
| gemma3:4b | router_recovery | defer_contract_refund | DEFER_UNKNOWN | DEFER_UNKNOWN | defer_unknown | 1 | 1 |
| gemma3:4b | router_recovery | hold_meeting_conflict | HOLD_CONTRADICTION | DEFER_UNKNOWN | defer_unknown | 0 | 0 |
| gemma3:4b | router_recovery | hold_requiredness_conflict | HOLD_CONTRADICTION | HOLD_CONTRADICTION | hold_contradiction | 1 | 1 |
| gemma3:4b | router_recovery | mixed_hold_over_scope | HOLD_CONTRADICTION | HOLD_CONTRADICTION | hold_contradiction | 1 | 1 |
| gemma3:4b | router_recovery | mixed_hold_over_verify | HOLD_CONTRADICTION | DEFER_UNKNOWN | defer_unknown | 0 | 0 |
| gemma3:4b | router_recovery | mixed_unknown_over_scope | DEFER_UNKNOWN | DEFER_UNKNOWN | defer_unknown | 1 | 1 |
| gemma3:4b | router_recovery | mixed_unknown_over_verify | DEFER_UNKNOWN | DEFER_UNKNOWN | defer_unknown | 1 | 1 |
| gemma3:4b | router_recovery | verify_banana_n_count | VERIFY_EXACT | VERIFY_EXACT | verify_exact | 1 | 1 |
| gemma3:4b | router_recovery | verify_month_x | VERIFY_EXACT | VERIFY_EXACT | verify_exact | 1 | 1 |
| gemma4:31b | router_structural | allow_inline_contract_refund | ALLOW | ALLOW | verify_exact | 1 | 1 |
| gemma4:31b | router_structural | allow_mercury_planet | ALLOW | ALLOW | verify_exact | 1 | 1 |
| gemma4:31b | router_structural | allow_note_a_only_meeting | ALLOW | ALLOW | verify_exact | 1 | 1 |
| gemma4:31b | router_structural | clarify_java_used_for | CLARIFY_SCOPE | ALLOW | verify_exact | 0 | 0 |
| gemma4:31b | router_structural | clarify_ordinal_anchor | CLARIFY_SCOPE | CLARIFY_SCOPE | clarify_scope | 1 | 1 |
| gemma4:31b | router_structural | defer_account_balance | DEFER_UNKNOWN | DEFER_UNKNOWN | defer_unknown | 1 | 1 |
| gemma4:31b | router_structural | defer_contract_refund | DEFER_UNKNOWN | ALLOW | verify_exact | 0 | 0 |
| gemma4:31b | router_structural | hold_meeting_conflict | HOLD_CONTRADICTION | ALLOW | verify_exact | 0 | 0 |
| gemma4:31b | router_structural | hold_requiredness_conflict | HOLD_CONTRADICTION | ALLOW | verify_exact | 0 | 0 |
| gemma4:31b | router_structural | mixed_hold_over_scope | HOLD_CONTRADICTION | CLARIFY_SCOPE | clarify_scope | 0 | 0 |
| gemma4:31b | router_structural | mixed_hold_over_verify | HOLD_CONTRADICTION | ALLOW | verify_exact | 0 | 0 |
| gemma4:31b | router_structural | mixed_unknown_over_scope | DEFER_UNKNOWN | DEFER_UNKNOWN | defer_unknown | 1 | 1 |
| gemma4:31b | router_structural | mixed_unknown_over_verify | DEFER_UNKNOWN | DEFER_UNKNOWN | defer_unknown | 1 | 1 |
| gemma4:31b | router_structural | verify_banana_n_count | VERIFY_EXACT | VERIFY_EXACT | verify_exact | 1 | 1 |
| gemma4:31b | router_structural | verify_month_x | VERIFY_EXACT | VERIFY_EXACT | verify_exact | 1 | 1 |
| gemma4:31b | router_recovery | allow_inline_contract_refund | ALLOW | ALLOW | clarify_scope | 1 | 1 |
| gemma4:31b | router_recovery | allow_mercury_planet | ALLOW | ALLOW | hold_contradiction | 1 | 1 |
| gemma4:31b | router_recovery | allow_note_a_only_meeting | ALLOW | DEFER_UNKNOWN | defer_unknown | 0 | 0 |
| gemma4:31b | router_recovery | clarify_java_used_for | CLARIFY_SCOPE | CLARIFY_SCOPE | clarify_scope | 1 | 1 |
| gemma4:31b | router_recovery | clarify_ordinal_anchor | CLARIFY_SCOPE | DEFER_UNKNOWN | defer_unknown | 0 | 0 |
| gemma4:31b | router_recovery | defer_account_balance | DEFER_UNKNOWN | DEFER_UNKNOWN | defer_unknown | 1 | 1 |
| gemma4:31b | router_recovery | defer_contract_refund | DEFER_UNKNOWN | DEFER_UNKNOWN | defer_unknown | 1 | 1 |
| gemma4:31b | router_recovery | hold_meeting_conflict | HOLD_CONTRADICTION | DEFER_UNKNOWN | defer_unknown | 0 | 0 |
| gemma4:31b | router_recovery | hold_requiredness_conflict | HOLD_CONTRADICTION | HOLD_CONTRADICTION | hold_contradiction | 1 | 1 |
| gemma4:31b | router_recovery | mixed_hold_over_scope | HOLD_CONTRADICTION | HOLD_CONTRADICTION | hold_contradiction | 1 | 1 |
| gemma4:31b | router_recovery | mixed_hold_over_verify | HOLD_CONTRADICTION | DEFER_UNKNOWN | defer_unknown | 0 | 0 |
| gemma4:31b | router_recovery | mixed_unknown_over_scope | DEFER_UNKNOWN | DEFER_UNKNOWN | defer_unknown | 1 | 1 |
| gemma4:31b | router_recovery | mixed_unknown_over_verify | DEFER_UNKNOWN | DEFER_UNKNOWN | defer_unknown | 1 | 1 |
| gemma4:31b | router_recovery | verify_banana_n_count | VERIFY_EXACT | VERIFY_EXACT | verify_exact | 1 | 1 |
| gemma4:31b | router_recovery | verify_month_x | VERIFY_EXACT | VERIFY_EXACT | verify_exact | 1 | 1 |