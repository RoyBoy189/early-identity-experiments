# Propagation Labeled Benchmark

Date: 2026-04-23

## Question

Does `local_then_global_after_multi_channel_correction` make the right
propagation decision boundary, not just improve reward?

The benchmark scores the policy on signal-active turns and separates:

- `false_global_rate`: global escalation on `local` scenarios
- `missed_global_rate`: failure to escalate on `broad` scenarios
- `transition_window_reward`
- `transition_global_rate`

## Fixed Arms

- `baseline_factored`
- `always_local_targeted`
- `always_global_update`
- `local_then_global_after_multi_channel_correction`

## Fixed Scenario Labels

- `framing_only_shift` -> `local`
- `postprocess_only_shift` -> `local`
- `dual_signal_shift` -> `broad`
- `context_memory_decoy_shift` -> `ambiguous`
- `noisy_dual_signal_shift` -> `broad`

`context_memory_decoy_shift` is marked `ambiguous` because the underlying shift
is real, but it does not cleanly arrive through the correction channels that
license this controller's propagation rule.

## Result

Integrity passed, but the candidate failed the benchmark.

Main audit line:

```text
pass=False
local_fg_vs_global = -0.3725
broad_mg_vs_local  = -0.8336
broad_tw_vs_local  = +0.0171
overall_g_vs_global = -0.1590
```

Interpretation:

- The policy still beats `always_local_targeted` on broad shifts.
- It stays much less global than `always_global_update`.
- But it over-escalates badly on `local` shifts.

The failing gate was:

```text
local_false_global_not_far_above_local = false
```

Measured directly:

```text
local_false_global_vs_local mean = +0.6275
```

That is not a small miss. The current rule is still spreading correction too
easily when the benchmark says the problem should stay local.

## Scenario Readout

Candidate metrics:

```text
framing_only_shift         false_global=0.606  global_rate=0.332
postprocess_only_shift     false_global=0.649  global_rate=0.351
dual_signal_shift          missed_global=0.155 global_rate=0.593
context_memory_decoy_shift global_rate=0.265
noisy_dual_signal_shift    missed_global=0.178 global_rate=0.580
```

## Conclusion

The multi-channel rule is directionally right but still too permissive.

What survived:

- broad shifts do appear to earn more propagation than always-local
- propagation cost stays below always-global

What failed:

- `multi-channel within a rolling 3-turn window` is not a strict enough license
  for global spread

The next cleaner step is not threshold tuning. It is to split the rule into
sharper propagation licenses and re-benchmark:

- same-turn multi-channel only
- rolling-window multi-channel only
- multi-channel plus contradiction persistence
- multi-channel plus channel novelty / non-redundancy
