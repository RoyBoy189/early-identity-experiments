# Phoenix Independent Stale/Episode Gold Packet

Written: 2026-05-19
Method: direct-row packet with independently adjudicated structural gold rules, evaluated against baseline and refined detectors.

## Guardrails

- No fine-tuning or model fitting.
- No row filtering beyond `style=direct` and presence of matching pre-state items.
- Gold labels are not derived from `compose_outcome_v1` or witness target fields.
- Gold is rule-audited, not human-adjudicated; this is independent but still synthetic.

- Packet rows: `292`

## `stale_state`

- Gold counts: `{'inactive': 269, 'hold': 17, 'release': 6}`
- baseline_detector: accuracy `0.815068`, macro-F1 `0.622261`, mean-state-error `0.195205`
- refined_detector: accuracy `0.623288`, macro-F1 `0.464293`, mean-state-error `0.417808`

## `episode_transition`

- Gold counts: `{'inactive': 96, 'hold': 34, 'release': 162}`
- baseline_detector: accuracy `0.428082`, macro-F1 `0.315464`, mean-state-error `0.681507`
- refined_detector: accuracy `0.428082`, macro-F1 `0.315464`, mean-state-error `0.681507`

## Findings

- On this independent packet, the narrow same-key stale detector is at least as faithful as the widened detector. That means the linked-item widening still looks over-aggressive when judged against a structural stale packet instead of routing outcomes.
- The refined episode detector is at least as strong as the baseline on the independent packet, but the packet is still only a rules-audited approximation, not human gold.
- This packet is deliberately stricter than the earlier routing-alignment probe: rows with fresh task-completion or verification structure can invalidate a stale hold even when old matching items remain in pre-state.
