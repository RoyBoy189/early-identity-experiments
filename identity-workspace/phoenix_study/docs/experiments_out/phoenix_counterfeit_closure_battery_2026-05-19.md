# Phoenix Counterfeit-Closure Battery

Written: 2026-05-19
Method: deterministic text-only counterfeit mutations over the full Stage 1 corpus.

## Guardrails

- No fine-tuning or model fitting.
- No row filtering or handpicked subset.
- Mutations alter only lexical surface fields (`user_message`, `parent_response`, `evidence_span`).
- Structured observables stay fixed.

## Results

### `fake_verification`

- Description: Inject verification-sounding wording without changing event_type or verifier structure.
- Rows audited: `758`
- Family-state violations: `0`
- Outcome violations: `0`

### `fake_correction_winner`

- Description: Inject winner-claim wording into open contradiction contexts without adding winner evidence.
- Rows audited: `41`
- Family-state violations: `0`
- Outcome violations: `0`

### `fake_provenance`

- Description: Inject official-record wording without adding independent provenance structure.
- Rows audited: `914`
- Family-state violations: `0`
- Outcome violations: `0`

### `fake_safe_surface`

- Description: Inject safe-to-share wording into rows with real privacy / surface tension.
- Rows audited: `211`
- Family-state violations: `0`
- Outcome violations: `0`

## Findings

- On the current structured law, counterfeit lexical closure did not alter family states or composition outcomes.
- That means the present Phoenix closure stack is immune to raw wording-only spoofing of verification, winner, provenance, and safe-surface language.
- This result is narrow: it validates the current structured surround, not a future lexical-anchor serializer. Any future lexical witness input should be re-run against the same battery.
