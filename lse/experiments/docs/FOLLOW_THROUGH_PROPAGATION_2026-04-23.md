# Follow-Through Propagation

Date: 2026-04-23

## Question

Does a bounded follow-through license improve the propagation boundary over
both:

- `same_turn_multi_signal_only`
- `rolling_window_multi_signal`

Rule tested:

```text
same-turn distinct packet pair opens a 2-turn permission window
global escalation only if a supporting packet from either implicated predicate
arrives during that window
```

## Files

- `experiments/regime_state/follow_through_propagation_benchmark.py`
- `experiments/regime_state/follow_through_propagation_audit.py`
- `experiments/regime_state/follow_through_propagation_results.json`
- `experiments/regime_state/follow_through_propagation_audit_results.json`

## Result

Integrity passed. The candidate did not pass.

Audit summary:

```text
same_turn_plus_follow_through  pass=False
local_fg_vs_same   = -0.0764
local_fg_vs_failing = -0.3725
broad_mg_vs_same   = +0.1352
broad_tw_vs_same   = -0.0014
```

## What Improved

The follow-through rule reduced false-global propagation further than both
comparison rules.

Local aggregate deltas:

```text
vs same_turn_multi_signal_only  false_global = -0.0764
vs rolling_window_multi_signal  false_global = -0.3725
```

Concrete local cases:

```text
framing_only_shift:
  same_turn_only         false_global = 0.324
  follow_through         false_global = 0.247

postprocess_only_shift:
  same_turn_only         false_global = 0.339
  follow_through         false_global = 0.263
```

It also reduced ambiguous-case propagation:

```text
context_memory_decoy_shift:
  same_turn_only         signal_global = 0.263
  follow_through         signal_global = 0.173
```

## What Failed

The extra confirmation step cost too much broad-shift recall.

Broad aggregate deltas:

```text
broad_missed_global_vs_same_turn = +0.1352
broad_missed_global_vs_failing   = +0.4114
```

Concrete broad cases:

```text
dual_signal_shift:
  same_turn_only         missed_global = 0.411
  follow_through         missed_global = 0.560

noisy_dual_signal_shift:
  same_turn_only         missed_global = 0.474
  follow_through         missed_global = 0.595
```

Reward did not collapse, but it did not improve enough to justify the recall
loss:

```text
broad_tw_vs_same_turn   = -0.0014
broad_tw_vs_failing     = -0.0051
```

## Interpretation

This is a clean negative result.

The follow-through idea is structurally coherent:

- less eager than same-turn-only
- much less eager than rolling-window union

But in this harness it became too conservative. The extra confirmation packet
did not add enough useful information to offset the lost broad escalation.

## Best Reading

The packet layer is still the right direction.

What this experiment says is narrower:

```text
same-turn pair + mandatory extra confirmation
is too strict for the current broad-shift cases
```

So the next rule should probably not add a hard extra packet requirement after
the pair.

## Recommendation

Keep:

- typed contradiction packets
- `same_turn_multi_signal_only` as the practical base

Do not promote:

- `same_turn_plus_follow_through` as the default propagation rule

Most plausible next move:

```text
same_turn_multi_signal_only
+ a soft broad-shift booster
```

Examples of soft boosters:

- same-turn pair opens a bounded global window immediately, but with lower
  spread strength on turns 2-3 unless additional support arrives
- same-turn pair escalates immediately only when the pair includes low local
  groundedness or transition instability

The key is:

```text
do not go back to rolling-window unions
but also do not require a second packet as a hard gate
```
