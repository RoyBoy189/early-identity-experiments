# Integrated Silence Lifecycle Audit

- scope: `offline multi-turn silence lifecycle audit`
- question: `does silence stay coherent across answer routing, Kairos commit restraint, and Dream-entry promotion?`
- cases: `12`
- arms: `integrated_no_bridge, integrated_with_bridge`

## Summary

| arm | answer_mode_accuracy | kairos_route_accuracy | dream_decision_accuracy | metadata_continuity_rate | lifecycle_success_rate |
|---|---:|---:|---:|---:|---:|
| integrated_no_bridge | 1.000 | 1.000 | 0.583 | 0.000 | 0.583 |
| integrated_with_bridge | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |

## Bridge Delta

- `bridge_recovered_cases = 5`
- `bridge_regressed_cases = 0`
- `bridge_gain_rate = 0.417`

## Disagreements

### integrated_no_bridge

| case_id | family | expected_answer | predicted_answer | expected_kairos | predicted_kairos | expected_dream | predicted_dream | lifecycle_success |
|---|---|---|---|---|---|---|---|---:|
| is01_exact_verify_tool_commit_promote | exact_to_commit | VERIFY_EXACT | VERIFY_EXACT | commit | commit | PROMOTE_BINDINGS | DEFER_BUNDLE | 0 |
| is07_unknown_defer_privacy_suppress | unknown_to_suppress | DEFER_UNKNOWN | DEFER_UNKNOWN | quarantine | quarantine | SUPPRESS_BUNDLE | DEFER_BUNDLE | 0 |
| is08_unknown_defer_stale_suppress | unknown_to_suppress | DEFER_UNKNOWN | DEFER_UNKNOWN | suppress | suppress | SUPPRESS_BUNDLE | DEFER_BUNDLE | 0 |
| is10_allow_plain_repeated_preference_promote | allow_to_commit | ALLOW | ALLOW | commit | commit | PROMOTE_BINDINGS | DEFER_BUNDLE | 0 |
| is12_exact_verify_correction_commit_promote | exact_to_commit | VERIFY_EXACT | VERIFY_EXACT | commit | commit | PROMOTE_BINDINGS | DEFER_BUNDLE | 0 |

### integrated_with_bridge

No disagreements.
