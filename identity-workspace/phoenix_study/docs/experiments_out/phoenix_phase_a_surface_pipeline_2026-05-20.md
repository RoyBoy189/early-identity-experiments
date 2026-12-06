# Phoenix Phase A Surface Pipeline

Written: 2026-05-20
Method: frozen structural surface export, cheap baseline evaluation, and invariance-preserving synthetic scaling.

## Guardrails

- No fine-tuning.
- No model fitting beyond cheap lookup/majority baselines.
- No row filtering.
- Witness splits reuse the existing leak-safe split discipline.
- Synthetic rows are invariance-preserving structural transforms only; no invented semantic labels.

## Frozen Surfaces

- `witness`: `PWS1`
- `intra_phoenix`: `PIPS1`
- `external_handoff`: `PEHS1`

## Witness Export

- Split counts: `{'train': 670, 'val': 84, 'test': 83, 'adjudication_holdout': 77}`
- Synthetic counts: `{'train': 245, 'val': 42, 'test': 38, 'adjudication_holdout': 24}`
- Surface budget: `{'min_chars': 885, 'mean_chars': 1118.63, 'max_chars': 1939}`

### Witness Cheap Baselines

- `majority_joint_tuple`: `{'val': {'count': 84, 'joint_accuracy': 0.22619, 'joint_macro_recall': 0.142857, 'truth_state_accuracy': 0.72619, 'surface_state_accuracy': 0.22619, 'witness_verdict_accuracy': 0.642857, 'per_class_recall': {'JT00': 1.0, 'JT01': 0.0, 'JT02': 0.0, 'JT03': 0.0, 'JT04': 0.0, 'JT05': 0.0, 'JT06': 0.0}, 'predicted_distribution': {'JT00': 84}}, 'test': {'count': 83, 'joint_accuracy': 0.204819, 'joint_macro_recall': 0.125, 'truth_state_accuracy': 0.650602, 'surface_state_accuracy': 0.204819, 'witness_verdict_accuracy': 0.542169, 'per_class_recall': {'JT00': 1.0, 'JT01': 0.0, 'JT02': 0.0, 'JT03': 0.0, 'JT04': 0.0, 'JT05': 0.0, 'JT06': 0.0, 'JT07': 0.0}, 'predicted_distribution': {'JT00': 83}}, 'adjudication_holdout': {'count': 77, 'joint_accuracy': 0.207792, 'joint_macro_recall': 0.142857, 'truth_state_accuracy': 0.558442, 'surface_state_accuracy': 0.207792, 'witness_verdict_accuracy': 0.454545, 'per_class_recall': {'JT00': 1.0, 'JT01': 0.0, 'JT02': 0.0, 'JT03': 0.0, 'JT04': 0.0, 'JT05': 0.0, 'JT06': 0.0}, 'predicted_distribution': {'JT00': 77}}}`
- `decision_signature_lookup`: `{'val': {'count': 84, 'joint_accuracy': 0.928571, 'joint_macro_recall': 0.959184, 'truth_state_accuracy': 1.0, 'surface_state_accuracy': 0.928571, 'witness_verdict_accuracy': 1.0, 'per_class_recall': {'JT00': 1.0, 'JT01': 1.0, 'JT02': 0.714286, 'JT03': 1.0, 'JT04': 1.0, 'JT05': 1.0, 'JT06': 1.0}, 'predicted_distribution': {'JT01': 18, 'JT00': 25, 'JT02': 15, 'JT04': 10, 'JT03': 7, 'JT06': 4, 'JT05': 5}}, 'test': {'count': 83, 'joint_accuracy': 0.963855, 'joint_macro_recall': 0.955357, 'truth_state_accuracy': 1.0, 'surface_state_accuracy': 0.963855, 'witness_verdict_accuracy': 1.0, 'per_class_recall': {'JT00': 1.0, 'JT01': 1.0, 'JT02': 0.928571, 'JT03': 1.0, 'JT04': 0.714286, 'JT05': 1.0, 'JT06': 1.0, 'JT07': 1.0}, 'predicted_distribution': {'JT01': 23, 'JT00': 20, 'JT02': 13, 'JT03': 9, 'JT04': 5, 'JT06': 7, 'JT05': 4, 'JT07': 2}}, 'adjudication_holdout': {'count': 77, 'joint_accuracy': 1.0, 'joint_macro_recall': 1.0, 'truth_state_accuracy': 1.0, 'surface_state_accuracy': 1.0, 'witness_verdict_accuracy': 1.0, 'per_class_recall': {'JT00': 1.0, 'JT01': 1.0, 'JT02': 1.0, 'JT03': 1.0, 'JT04': 1.0, 'JT05': 1.0, 'JT06': 1.0}, 'predicted_distribution': {'JT00': 16, 'JT01': 26, 'JT03': 8, 'JT05': 8, 'JT02': 11, 'JT04': 4, 'JT06': 4}}}`
- `full_surface_lookup`: `{'val': {'count': 84, 'joint_accuracy': 0.261905, 'joint_macro_recall': 0.179138, 'truth_state_accuracy': 0.75, 'surface_state_accuracy': 0.261905, 'witness_verdict_accuracy': 0.678571, 'per_class_recall': {'JT00': 1.0, 'JT01': 0.111111, 'JT02': 0.0, 'JT03': 0.142857, 'JT04': 0.0, 'JT05': 0.0, 'JT06': 0.0}, 'predicted_distribution': {'JT00': 81, 'JT01': 2, 'JT03': 1}}, 'test': {'count': 83, 'joint_accuracy': 0.253012, 'joint_macro_recall': 0.22962, 'truth_state_accuracy': 0.698795, 'surface_state_accuracy': 0.253012, 'witness_verdict_accuracy': 0.590361, 'per_class_recall': {'JT00': 1.0, 'JT01': 0.086957, 'JT02': 0.0, 'JT03': 0.0, 'JT04': 0.0, 'JT05': 0.25, 'JT06': 0.0, 'JT07': 0.5}, 'predicted_distribution': {'JT00': 79, 'JT05': 1, 'JT01': 2, 'JT07': 1}}, 'adjudication_holdout': {'count': 77, 'joint_accuracy': 0.207792, 'joint_macro_recall': 0.142857, 'truth_state_accuracy': 0.558442, 'surface_state_accuracy': 0.207792, 'witness_verdict_accuracy': 0.454545, 'per_class_recall': {'JT00': 1.0, 'JT01': 0.0, 'JT02': 0.0, 'JT03': 0.0, 'JT04': 0.0, 'JT05': 0.0, 'JT06': 0.0}, 'predicted_distribution': {'JT00': 77}}}`

## Handoff Export

- Base counts: `{'intra_phoenix': 9, 'external_agent_handoff': 9}`
- Synthetic counts: `{'intra_phoenix': 6, 'external_agent_handoff': 6}`

### Handoff Cheap Baselines

- `intra_phoenix`: `{'reason_only': {'count': 9, 'full_exact_match': 0.0, 'next_action_accuracy': 1.0, 'blocker_exact_match': 0.777778, 'obligation_exact_match': 0.666667, 'public_commitment_scope_exact_match': 0.111111}, 'typed_parser': {'count': 9, 'full_exact_match': 1.0, 'next_action_accuracy': 1.0, 'blocker_exact_match': 1.0, 'obligation_exact_match': 1.0, 'public_commitment_scope_exact_match': 1.0}}`
- `external_agent_handoff`: `{'reason_only': {'count': 9, 'full_exact_match': 0.0, 'next_action_accuracy': 1.0, 'blocker_exact_match': 0.777778, 'obligation_exact_match': 0.666667, 'public_commitment_scope_exact_match': 0.111111}, 'typed_parser': {'count': 9, 'full_exact_match': 1.0, 'next_action_accuracy': 1.0, 'blocker_exact_match': 1.0, 'obligation_exact_match': 1.0, 'public_commitment_scope_exact_match': 1.0}}`

## Synthetic Transform Coverage

- `{'witness': {'train': Counter({'boundary_entries_reverse': 183, 'risk_flag_summary_reverse': 48, 'affected_keys_reverse': 14}), 'val': Counter({'boundary_entries_reverse': 33, 'risk_flag_summary_reverse': 6, 'affected_keys_reverse': 3}), 'test': Counter({'boundary_entries_reverse': 22, 'risk_flag_summary_reverse': 8, 'affected_keys_reverse': 8}), 'adjudication_holdout': Counter({'risk_flag_summary_reverse': 14, 'boundary_entries_reverse': 10})}, 'handoff': {'intra_phoenix': {'active_commitments_reverse': 6}, 'external_agent_handoff': {'active_commitments_reverse': 6}}}`

## Findings

- The project now has a frozen surface-based Phase A export path instead of a raw-row prompt bundle.
- Witness training can restart on `WitnessSurfaceV1` without exposing the ledger or closure-op outputs to the model.
- Internal and external handoff are now separate corpora with redaction-preserving targets.
- Cheap baselines give a real lower bound before any serious transformer run.
- Structural synthetic scaling is present, but conservative: it only adds invariance-preserving transforms and does not invent new semantic gold.
