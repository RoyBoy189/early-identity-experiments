# Selective Neighborhood Propagation

Date: 2026-04-23

## Question

If graded soft propagation was too diffuse, does selective neighborhood
propagation improve the tradeoff?

Tested rule:

```text
same-turn distinct packet pair opens a 3-turn window
framing spreads mildly to context + augment
postprocess spreads mildly to memory
unrelated channels stay at baseline
```

This kept the trigger and timing from the graded propagation run fixed. The
main change was radius.

## Files

- `experiments/regime_state/selective_neighborhood_propagation_experiment.py`
- `experiments/regime_state/selective_neighborhood_propagation_audit.py`
- `experiments/regime_state/selective_neighborhood_propagation_results.json`
- `experiments/regime_state/selective_neighborhood_propagation_audit_results.json`

## Result

Integrity passed. The candidate did not pass.

Audit summary:

```text
same_turn_selective_neighborhood pass=False
local_false_nonlocal_vs_soft = +0.0039
broad_reward_vs_soft         = -0.0006
broad_reward_vs_same_turn    = -0.0119
overall_spread_count_vs_soft = -0.4370
ambiguous_reward_vs_soft     = -0.0007
```

## What Improved

The selective neighborhood arm reduced spread width substantially relative to
the diffuse soft version:

```text
overall_spread_count_vs_soft = -0.4370
broad_spread_count_vs_soft   = -0.6330
local_spread_count_vs_soft   = -0.3300
```

Concrete broad cases:

```text
dual_signal_shift:
  soft_propagation           spread_count = 4.106
  selective_neighborhood     spread_count = 3.494

noisy_dual_signal_shift:
  soft_propagation           spread_count = 4.000
  selective_neighborhood     spread_count = 3.346
```

It also kept the local false-nonlocal rate essentially flat relative to the
diffuse soft version:

```text
local_false_nonlocal_vs_soft = +0.0039
```

So the radius change worked mechanically.

## What Failed

The narrower spread did not produce a reward win.

Broad aggregate reward:

```text
broad_reward_vs_soft      = -0.0006
broad_reward_vs_same_turn = -0.0119
broad_reward_vs_global    = -0.0254
```

Broad nonlocal recall also did not materially improve relative to the soft
reference:

```text
broad_missed_nonlocal_vs_soft = +0.0056
```

Concrete broad cases:

```text
dual_signal_shift:
  soft_propagation           tw = 0.422
  selective_neighborhood     tw = 0.423

noisy_dual_signal_shift:
  soft_propagation           tw = 0.433
  selective_neighborhood     tw = 0.431
```

So one broad case improved slightly and the other regressed slightly. The net
effect was basically neutral-to-negative.

## Interpretation

This is another useful negative result.

The selective neighborhood hypothesis was:

```text
keep the same propagation trigger
reduce the spread radius
recover reward by targeting only relevant adjacent channels
```

What happened instead was:

```text
spread got narrower
but the reward signal did not get better
```

That suggests the main issue is not just "all-channel spread is too wide."

A narrower radius alone is not enough.

## Best Reading

The current evidence now points to a sharper conclusion:

```text
the unresolved problem is probably propagation timing / persistence,
not just propagation radius
```

We can shrink radius successfully. That part is real.

What we still cannot do is turn that structural cleanliness into a better
transition-recovery policy.

## Recommendation

Keep:

- typed contradiction packets
- the distinction between full-global rewrite and nonlocal spread
- `same_turn_multi_signal_only` as the strongest practical reference

Do not promote:

- `same_turn_selective_neighborhood` as the new default

Most plausible next move:

```text
stop widening the propagation family for a round
and test explicit undefined / abstention / verify-exact surfaces instead
```

If propagation work continues, it should probably target:

- escalation timing
- persistence duration
- or a stricter condition for when any nonlocal mode is entered

not just another radius variant
