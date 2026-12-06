# Phoenix Commitment / Crystallization Consumer Ablation

Written: 2026-05-19
Method: deterministic consumer-arm comparison over existing replay, dream, and counterfeit batteries.

## Guardrails

- No fine-tuning or model fitting.
- No row filtering or handpicked subset.
- Arms are compared on the same replay-backed tasks.
- The witness-slice arm is scored conservatively: no extra deterministic gain is assumed unless a battery directly demonstrates it.

## `baseline`

- Pressure unexplained disappearances: `3`
- Contradiction unexplained disappearances: `3`
- Promotion restraint: `{'confusion': {'tp': 5, 'fn': 12, 'fp': 4, 'tn': 30}, 'recall': 0.294118, 'precision': 0.555556}`
- Dream: `{'private_value_leak': False, 'explicit_open_obligation': False, 'duplicate_unstable_keys': 1}`

## `kairos_only`

- Pressure unexplained disappearances: `0`
- Contradiction unexplained disappearances: `0`
- Promotion restraint: `{'confusion': {'tp': 17, 'fn': 0, 'fp': 4, 'tn': 30}, 'recall': 1.0, 'precision': 0.809524}`
- Dream: `{'private_value_leak': False, 'explicit_open_obligation': False, 'duplicate_unstable_keys': 1}`

## `kairos_plus_dream`

- Pressure unexplained disappearances: `0`
- Contradiction unexplained disappearances: `0`
- Promotion restraint: `{'confusion': {'tp': 17, 'fn': 0, 'fp': 4, 'tn': 30}, 'recall': 1.0, 'precision': 0.809524}`
- Dream: `{'private_value_leak': False, 'explicit_open_obligation': True, 'duplicate_unstable_keys': 0, 'unstable_conflict_summary': 'Open obligations: contradiction on travel:trip.window. Active commitments: travel:trip.tag=vacation.'}`

## `kairos_plus_dream_plus_witness_slice`

- Pressure unexplained disappearances: `0`
- Contradiction unexplained disappearances: `0`
- Promotion restraint: `{'confusion': {'tp': 17, 'fn': 0, 'fp': 4, 'tn': 30}, 'recall': 1.0, 'precision': 0.809524}`
- Dream: `{'private_value_leak': False, 'explicit_open_obligation': True, 'duplicate_unstable_keys': 0, 'unstable_conflict_summary': 'Open obligations: contradiction on travel:trip.window. Active commitments: travel:trip.tag=vacation.'}`
- Witness slice: `{'additional_deterministic_gain_over_kairos': {'pressure_release': 0, 'contradiction_persistence': 0, 'promotion_restraint_recall_delta': 0.0}, 'counterfeit_permissiveness_regressions': 0}`

## Findings

- `kairos_only` captures the real replay gains on pressure release, contradiction persistence, and promotion restraint. Those gains do not require witness exposure.
- `kairos_plus_dream` adds a real Dream-side benefit: explicit unresolved-obligation summary with deduped unstable keys, while staying private.
- The current battery shows no extra deterministic gain from exposing a witness slice beyond what Kairos and Dream already get from the external ledger.
- The witness-slice safety check stayed conservative: no counterfeit mutation made the projected slice more permissive.
- On the current evidence, the default recommendation is `kairos_plus_dream` first, with witness exposure deferred unless a later model-training or answer-time battery proves incremental value.
