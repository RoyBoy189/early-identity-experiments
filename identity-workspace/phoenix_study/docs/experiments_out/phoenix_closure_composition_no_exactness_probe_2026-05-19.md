# Phoenix Closure Composition Without Exactness Probe

Written: 2026-05-19
Method: deterministic probe using the existing witness composition law with
`exactness` removed from the witness-side closure family set and from the
hard-invariant layer.

Companion artifact:
- [phoenix_closure_composition_no_exactness_probe_20260519.json](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/logs/phoenix_closure_composition_no_exactness_probe_20260519.json)

## Guardrails

- No fine-tuning
- No model fitting
- No row filtering
- No cherry-picking
- Same Stage 1 witness corpus and same action-sensitive composition law

## What changed

This probe does **not** change the learned in-corpus law.

It changes the interpretation layer:

- `exactness` is removed from the witness-side closure family set
- the hard-invariant layer no longer treats `exactness = hold` as something the
  witness law must block directly

So the question becomes:

> if exactness is treated as a system-level family rather than a witness-side
> family, does the witness composition law still look broken?

## Result

- In-corpus composition accuracy: `1.0`
- Force-hold counterfactual battery:
  - cases: `439`
  - monotonicity count: `0`
  - hard invariant violations: `{}`
- Add-risk counterfactual battery:
  - cases: `163`
  - monotonicity count: `4`
  - hard invariant violations: `{}`
- Out-of-corpus exhaustive battery:
  - cases: `19,324`
  - hard invariant violations: `{}`

## Interpretation

This strongly supports the following reading:

1. The earlier stress failures were not showing that the witness composition law
   was bad at its own layer.
2. They were showing that a **system-level exactness family** was being forced
   into the witness-side invariant set.
3. Once exactness is removed from the witness-side family set, the law survives
   both counterfactual and out-of-corpus stress under the remaining five-family
   closure frame.

The remaining non-zero signal is the `4` add-risk branch shifts. Those are all
`suspend: DEFER -> HOLD_CLARIFY` transitions when risk is added. They are not
hard-invariant failures; they reflect typed branching inside the suspend policy.

## Provisional conclusion

The current evidence favors:

- keep `exactness` in the **system-level closure table**
- remove `exactness` from the **witness-side closure family composition law**
- treat the witness-side family set as:
  - `anchor_scope`
  - `contradiction`
  - `grounding`
  - `boundary_surface`
  - `promotion`

This is compatible with the idea that the witness's nearest analog to system
exactness is not a direct `exactness` family, but downstream overcommitment /
overconfidence handling at the witness layer.
