# Graded Propagation Experiment

Date: 2026-04-23

## Question

Can a graded propagation rule beat the binary local-vs-global boundary?

Tested rule:

```text
same-turn distinct packet pair opens a 3-turn soft propagation window
active current contradiction channels get scale 1.35
seeded contradiction channels get scale 1.18
other channels get mild nonlocal scale 1.10
```

## Files

- `experiments/regime_state/graded_propagation_experiment.py`
- `experiments/regime_state/graded_propagation_audit.py`
- `experiments/regime_state/graded_propagation_results.json`
- `experiments/regime_state/graded_propagation_audit_results.json`

## Result

Integrity passed. The candidate did not pass.

Audit summary:

```text
same_turn_soft_propagation pass=False
local_false_nonlocal_vs_same_turn = +0.0142
local_false_global_vs_same_turn   = -0.3313
broad_missed_nonlocal_vs_same_turn = -0.0532
broad_tw_vs_same_turn             = -0.0113
ambiguous_nonlocal_vs_same_turn   = +0.0553
overall_full_global_vs_same_turn  = -0.2520
overall_nonlocal_vs_same_turn     = +0.1053
```

## What Improved

The graded arm eliminated full-global rewrite behavior in the candidate itself:

```text
signal_global = 0.000 on all scenarios
```

Compared with `same_turn_multi_signal_only`, it sharply reduced full-global use:

```text
local_false_global_vs_same_turn  = -0.3313
overall_full_global_vs_same_turn = -0.2520
```

It also improved broad nonlocal coverage relative to `same_turn_multi_signal_only`:

```text
broad_missed_nonlocal_vs_same_turn = -0.0532
```

Concrete broad cases:

```text
dual_signal_shift:
  same_turn_only         missed_nonlocal = 0.411
  graded_soft            missed_nonlocal = 0.379

noisy_dual_signal_shift:
  same_turn_only         missed_nonlocal = 0.474
  graded_soft            missed_nonlocal = 0.400
```

## What Failed

The extra soft spread did not convert into better broad-shift reward.

Reward deltas:

```text
broad_tw_vs_same_turn = -0.0113
broad_tw_vs_global    = -0.0248
```

The candidate also spread more often than `same_turn_multi_signal_only` on cases
where that extra spread was not justified enough:

```text
ambiguous_nonlocal_vs_same_turn = +0.0553
overall_nonlocal_vs_same_turn   = +0.1053
```

Concrete local and ambiguous cases:

```text
framing_only_shift:
  same_turn_only         false_nonlocal = 0.324
  graded_soft            false_nonlocal = 0.342

postprocess_only_shift:
  same_turn_only         false_nonlocal = 0.339
  graded_soft            false_nonlocal = 0.349

context_memory_decoy_shift:
  same_turn_only         signal_nonlocal = 0.263
  graded_soft            signal_nonlocal = 0.250
```

The ambiguous case was slightly lower in raw scenario means, but the aggregate
audit still failed because the candidate stayed more nonlocal overall than the
same-turn reference once the full seed distribution was compared.

## Interpretation

This is a useful negative result.

The graded arm proved that:

```text
you can replace full-global rewrite with soft spread
```

But it also showed:

```text
soft all-channel spread is still too diffuse
```

The soft window fired more broadly, including outside the strongest broad-shift
situations, and the extra nonlocal coverage did not buy enough reward.

So the current bottleneck is not simply:

```text
binary propagation is too harsh
```

It is narrower:

```text
the radius of soft spread is still too wide
```

## Best Reading

The experiment supports a more specific silence claim:

```text
propagation should be graded
but not by lightly boosting every channel
```

Soft spread probably has to be more selective than:

- implicated channels
- plus everything else at low gain

## Recommendation

Keep:

- typed contradiction packets
- `same_turn_multi_signal_only` as the strongest current reference
- the distinction between `nonlocal spread` and `full global rewrite`

Do not promote:

- `same_turn_soft_propagation` as the new default

Most plausible next move:

```text
test selective neighborhood propagation
instead of all-channel soft propagation
```

Example direction:

- keep strong scale only on implicated channels
- allow mild spread only to one or two structurally related channels
- do not give every channel a nonlocal boost
