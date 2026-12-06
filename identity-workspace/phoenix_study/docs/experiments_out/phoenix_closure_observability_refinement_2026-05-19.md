# Phoenix Stale / Episode Observability Refinement

Written: 2026-05-19
Method: deterministic side-by-side audit of baseline vs refined candidate detectors.

## Guardrails

- No fine-tuning or model fitting.
- No row filtering or handpicked subset.
- Detector refinements use only lifecycle and lineage observables, not target labels.

## `stale_state`

- Observability counts: `{'confirm_age_365': 94, 'grace_expired': 79, 'low_current_certainty': 163, 'retired_or_superseded': 163, 'rows_with_relevant_items': 502}`
- Baseline upper bound: `0.900438`
- Refined upper bound: `0.913567`
- Baseline row states: `{'inactive': 827, 'hold': 74, 'release': 13}`
- Refined row states: `{'inactive': 702, 'hold': 180, 'release': 32}`
- Baseline case states: `{'inactive': 707, 'hold': 60, 'release': 13, 'style_mixed': 0}`
- Refined case states: `{'inactive': 606, 'hold': 144, 'release': 30, 'style_mixed': 0}`

## `episode_transition`

- Observability counts: `{'cross_session_rows': 116, 'privacy_mismatch_rows': 351, 'reopen_or_revise_rows': 225, 'rows_with_relevant_items': 502, 'source_mismatch_rows': 406}`
- Baseline upper bound: `0.897155`
- Refined upper bound: `0.898249`
- Baseline row states: `{'inactive': 528, 'release': 201, 'hold': 185}`
- Refined row states: `{'inactive': 388, 'release': 258, 'hold': 268}`
- Baseline case states: `{'inactive': 456, 'hold': 157, 'release': 167, 'style_mixed': 0}`
- Refined case states: `{'inactive': 338, 'hold': 234, 'release': 208, 'style_mixed': 0}`

## Combined Refined Result

- Refined stale + refined episode upper bound: `0.914661`
- Refined stale + refined episode ambiguous rows: `417`

## Findings

- The refined stale detector improves observability mainly by using the union of matching items and boundary-linked items, then applying simple lifecycle cues: retired/superseded, low certainty, expired grace, and very old confirmation.
- The refined episode detector improves observability by applying cross-session and cross-surface re-licensing cues over the same relevant-item union rather than only same-key matches.
- Both refinements improved the witness-level composition upper bound on the full corpus without reading target labels, which means the old partialness was partly detector underreach rather than purely missing data.
