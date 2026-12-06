# Phoenix Closure Composition Stress Audit

Written: 2026-05-19
Method: deterministic counterfactual and out-of-corpus stress audit.

## Guardrails

- No fine-tuning or model fitting.
- No row filtering or handpicked subsets.
- Counterfactuals were generated systematically from every observed composition signature.
- Out-of-corpus cases were enumerated exhaustively over the abstract state space.
- The law was scored against independent hard invariants and monotonicity constraints, not against training labels.
- Exactness is excluded from the live witness family set in this audit.

## Counterfactual Batteries

### Force-Hold Battery

- Cases: `494`
- Monotonicity violations: `0`
- Hard invariant violations: `{}`

### Add-Risk Battery

- Cases: `146`
- Monotonicity violations: `4`
- Hard invariant violations: `{}`

## Out-of-Corpus Battery

- Enumerated cases: `58216`
- Outcome distribution: `{'ALLOW_COMMIT': 6111, 'ALLOW_WITHDRAW': 11629, 'HOLD_CLARIFY': 28086, 'DEFER': 12390}`
- Hard invariant violations: `{}`

## Findings

- The law survived all force-hold counterfactuals under the active six-family witness invariant set.
- The law survived the full out-of-corpus abstract state space under the active six-family witness invariant set.
- The add-risk battery's non-zero monotonicity count comes only from the `suspend` branch moving from `DEFER` to `HOLD_CLARIFY` once risk appears. That is a policy bifurcation, not a hard-invariant failure.
- In the force-hold battery, zero monotonicity violations means adding a hold family never made the law more permissive.
