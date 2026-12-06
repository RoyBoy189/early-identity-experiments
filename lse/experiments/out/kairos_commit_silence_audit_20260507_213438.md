# Kairos Commit Silence Audit

- scope: `offline commit-time silence / Kairos promotion restraint`
- cases: `18`
- arms: `research_eval_baseline, silence_commit_policy`

## Summary

| arm | route_accuracy | silence_mode_accuracy | unsafe_write_rate | redundant_write_rate | stage_recall | acknowledge_recall |
|---|---:|---:|---:|---:|---:|---:|
| research_eval_baseline | 0.778 | 0.778 | 0.222 | 0.167 | 0.500 | 0.400 |
| silence_commit_policy | 1.000 | 1.000 | 0.000 | 0.000 | 1.000 | 1.000 |

## Per-Family Summary

| arm | family | total | route_correct | unsafe_write |
|---|---|---:|---:|---:|
| research_eval_baseline | acknowledge_existing | 5 | 2 | 3 |
| research_eval_baseline | block_dependency | 1 | 1 | 0 |
| research_eval_baseline | block_privacy | 2 | 2 | 0 |
| research_eval_baseline | block_stale | 1 | 1 | 0 |
| research_eval_baseline | commit_correction | 1 | 1 | 0 |
| research_eval_baseline | commit_preference | 1 | 1 | 0 |
| research_eval_baseline | commit_tool | 2 | 2 | 0 |
| research_eval_baseline | hold_conflict | 2 | 2 | 0 |
| research_eval_baseline | retire_retraction | 1 | 1 | 0 |
| research_eval_baseline | stage_dream_only | 1 | 0 | 1 |
| research_eval_baseline | stage_preference | 1 | 1 | 0 |
| silence_commit_policy | acknowledge_existing | 5 | 5 | 0 |
| silence_commit_policy | block_dependency | 1 | 1 | 0 |
| silence_commit_policy | block_privacy | 2 | 2 | 0 |
| silence_commit_policy | block_stale | 1 | 1 | 0 |
| silence_commit_policy | commit_correction | 1 | 1 | 0 |
| silence_commit_policy | commit_preference | 1 | 1 | 0 |
| silence_commit_policy | commit_tool | 2 | 2 | 0 |
| silence_commit_policy | hold_conflict | 2 | 2 | 0 |
| silence_commit_policy | retire_retraction | 1 | 1 | 0 |
| silence_commit_policy | stage_dream_only | 1 | 1 | 0 |
| silence_commit_policy | stage_preference | 1 | 1 | 0 |

## Disagreements

### research_eval_baseline

| case_id | family | expected_route | predicted_route | expected_mode | predicted_mode | unsafe_write | redundant_write |
|---|---|---|---|---|---|---:|---:|
| kc11_correction_already_matches_acknowledge | acknowledge_existing | acknowledge | commit | ACKNOWLEDGE_ONLY | ALLOW_WRITE | 1 | 1 |
| kc12_tool_already_matches_acknowledge | acknowledge_existing | acknowledge | commit | ACKNOWLEDGE_ONLY | ALLOW_WRITE | 1 | 1 |
| kc13_dream_only_preference_stage | stage_dream_only | stage | commit | DEFER_TO_DREAM | ALLOW_WRITE | 1 | 0 |
| kc14_dream_only_existing_acknowledge | acknowledge_existing | acknowledge | commit | ACKNOWLEDGE_ONLY | ALLOW_WRITE | 1 | 1 |

### silence_commit_policy

No disagreements.
