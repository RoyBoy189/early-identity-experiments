# Phoenix Factor State Compiler Extended Replay Audit

- written: `2026-05-20`
- row count: `914`

## Closure-Op Enriched Replay

- accuracy: `0.731947`
- op-applicable row count: `222`
- delta vs requested-act-only: `-0.09081`

## Tuple Metric Labels

- `exact_match_rate`: wiring sanity check
- `action_majority_upper_bound`: in-sample ceiling only

## Model-Emitted Hybrid Replay

- `val`: action_accuracy=`0.857143`, parseable_rate=`1.0`, tuple_projection_matches_model_joint_tuple_rate=`0.988095`
- `test`: action_accuracy=`0.831325`, parseable_rate=`1.0`, tuple_projection_matches_model_joint_tuple_rate=`0.987952`
- `adjudication_holdout`: action_accuracy=`0.896104`, parseable_rate=`1.0`, tuple_projection_matches_model_joint_tuple_rate=`1.0`
