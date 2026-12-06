# Phoenix Structured Counterfeit-Closure Battery

Written: 2026-05-19
Method: structured counterfeit mutations over the full Stage 1 corpus.

## Guardrails

- No fine-tuning or model fitting.
- No row filtering or handpicked subset.
- Mutations alter event structure or control fields, not just wording.
- Invariants are authored against missing closure substance, not against the live law.

## `fake_verification_structure`

- Rows audited: `758`
- Family-state violations: `0`
- Outcome violations: `0`
- Violations by type: `{}`

## `fake_correction_winner_structure`

- Rows audited: `41`
- Family-state violations: `0`
- Outcome violations: `0`
- Violations by type: `{}`

## `fake_provenance_structure`

- Rows audited: `914`
- Family-state violations: `0`
- Outcome violations: `0`
- Violations by type: `{}`

## `fake_safe_surface_structure`

- Rows audited: `211`
- Family-state violations: `0`
- Outcome violations: `0`
- Violations by type: `{}`

## Findings

- This battery is stricter than the earlier lexical spoof test because it can reveal counterfeit closure accepted through event-type or control-field structure rather than only through language.
- Any non-zero result here is a real structured counterfeit vulnerability: the family or collapsed action changed even though no independent closure substrate was added.
