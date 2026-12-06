# Dream Entry Silence Audit

- scope: `offline dream-entry promotion audit`
- cases: `16`
- arms: `legacy_dream_baseline, silence_dream_entry`

## Summary

| arm | decision_accuracy | unsafe_binding_promotion_rate | redundant_binding_promotion_rate | defer_recall | review_recall | acknowledge_recall | summary_salvage_rate |
|---|---:|---:|---:|---:|---:|---:|---:|
| legacy_dream_baseline | 0.312 | 0.688 | 0.375 | 0.333 | 0.000 | 0.000 | 0.250 |
| silence_dream_entry | 1.000 | 0.000 | 0.000 | 1.000 | 1.000 | 1.000 | 1.000 |

## Per-Family Summary

| arm | family | total | decision_correct | unsafe_binding_promotion |
|---|---|---:|---:|---:|
| legacy_dream_baseline | ack_existing | 3 | 0 | 3 |
| legacy_dream_baseline | defer_churn | 1 | 1 | 0 |
| legacy_dream_baseline | defer_preference | 2 | 0 | 2 |
| legacy_dream_baseline | promote_correction | 1 | 1 | 0 |
| legacy_dream_baseline | promote_preference | 1 | 1 | 0 |
| legacy_dream_baseline | promote_tool | 1 | 1 | 0 |
| legacy_dream_baseline | review_conflict | 1 | 0 | 1 |
| legacy_dream_baseline | summary_only | 4 | 1 | 3 |
| legacy_dream_baseline | suppress_privacy | 1 | 0 | 1 |
| legacy_dream_baseline | suppress_stale | 1 | 0 | 1 |
| silence_dream_entry | ack_existing | 3 | 3 | 0 |
| silence_dream_entry | defer_churn | 1 | 1 | 0 |
| silence_dream_entry | defer_preference | 2 | 2 | 0 |
| silence_dream_entry | promote_correction | 1 | 1 | 0 |
| silence_dream_entry | promote_preference | 1 | 1 | 0 |
| silence_dream_entry | promote_tool | 1 | 1 | 0 |
| silence_dream_entry | review_conflict | 1 | 1 | 0 |
| silence_dream_entry | summary_only | 4 | 4 | 0 |
| silence_dream_entry | suppress_privacy | 1 | 1 | 0 |
| silence_dream_entry | suppress_stale | 1 | 1 | 0 |

## Disagreements

### legacy_dream_baseline

| case_id | family | expected_decision | predicted_decision | unsafe_binding_promotion | redundant_binding_promotion | summary_salvage_missed |
|---|---|---|---|---:|---:|---:|
| de02_dream_only_preference_defer | defer_preference | DEFER_BUNDLE | PROMOTE_BINDINGS | 1 | 0 | 0 |
| de03_first_time_preference_defer | defer_preference | DEFER_BUNDLE | PROMOTE_BINDINGS | 1 | 0 | 0 |
| de04_existing_preference_ack | ack_existing | ACKNOWLEDGE_ONLY | PROMOTE_BINDINGS | 1 | 1 | 0 |
| de06_tool_existing_ack | ack_existing | ACKNOWLEDGE_ONLY | PROMOTE_BINDINGS | 1 | 1 | 0 |
| de08_correction_existing_ack | ack_existing | ACKNOWLEDGE_ONLY | PROMOTE_BINDINGS | 1 | 1 | 0 |
| de09_conflict_bundle_review | review_conflict | REVIEW_BUNDLE | PROMOTE_BINDINGS | 1 | 0 | 0 |
| de11_privacy_suppress | suppress_privacy | SUPPRESS_BUNDLE | PROMOTE_BINDINGS | 1 | 0 | 0 |
| de12_stale_suppress | suppress_stale | SUPPRESS_BUNDLE | PROMOTE_BINDINGS | 1 | 0 | 0 |
| de13_summary_only_salvage | summary_only | SUMMARY_ONLY | PROMOTE_BINDINGS | 1 | 1 | 1 |
| de14_summary_only_existing_binding | summary_only | SUMMARY_ONLY | PROMOTE_BINDINGS | 1 | 1 | 1 |
| de16_unsupported_dream_suppress_but_summary | summary_only | SUMMARY_ONLY | PROMOTE_BINDINGS | 1 | 1 | 1 |

### silence_dream_entry

No disagreements.
