# Semantic Packet Propagation

Date: 2026-04-23

## Question

Can a minimal Narsese-inspired semantic layer improve the propagation decision
boundary for silence?

The goal was not to build a new language. The goal was to replace raw signal
counting with typed contradiction packets and test stricter escalation rules.

## Implemented Layer

New helper:

- `experiments/regime_state/silence_semantics.py`

Minimal packet fields:

- `predicate_class`
- `belief_action`
- `source`
- `groundedness`
- `independence_group`
- `authority_level`

Current packet mapping:

- `reask` -> `framing`, `refine`, `answer_structure`
- `correction` -> `postprocess`, `replace`, `output_surface`

This is intentionally small. It is not full Narsese syntax.

## Fixed Benchmark Arms

- `baseline_factored`
- `always_local_targeted`
- `always_global_update`
- `rolling_window_multi_signal`
- `same_turn_multi_signal_only`
- `semantic_cluster_promote`
- `semantic_pair_persistence`

Semantic candidates:

1. `same_turn_multi_signal_only`
   - escalate only on a same-turn distinct-predicate packet pair

2. `semantic_cluster_promote`
   - same-turn packet pair
   - plus the same packet-cluster observed at least twice in the last 4
     signal-active turns

3. `semantic_pair_persistence`
   - same-turn packet pair
   - plus each implicated predicate observed in at least 2 of the last 4
     signal-active turns

## Result

Integrity passed. No candidate passed the fixed audit.

Audit summary:

```text
same_turn_multi_signal_only      pass=False
semantic_cluster_promote         pass=False
semantic_pair_persistence        pass=False
```

## What Improved

All semantic packet rules substantially reduced false-global propagation on
local shifts relative to the failing rolling-window rule.

Examples:

```text
rolling_window_multi_signal local false_global:
  framing_only_shift      0.606
  postprocess_only_shift  0.649

same_turn_multi_signal_only:
  framing_only_shift      0.324
  postprocess_only_shift  0.339

semantic_cluster_promote:
  framing_only_shift      0.155
  postprocess_only_shift  0.161

semantic_pair_persistence:
  framing_only_shift      0.265
  postprocess_only_shift  0.262
```

This is a real gain. The semantic layer did make the controller more selective.

## What Failed

The stricter packet rules under-escalated on broad shifts.

Aggregate deltas versus the failing rolling-window rule:

```text
same_turn_multi_signal_only:
  local_false_global_vs_failing = -0.2961
  broad_missed_global_vs_failing = +0.2762
  broad_tw_vs_failing = -0.0037

semantic_cluster_promote:
  local_false_global_vs_failing = -0.4693
  broad_missed_global_vs_failing = +0.4456
  broad_tw_vs_failing = -0.0086

semantic_pair_persistence:
  local_false_global_vs_failing = -0.3641
  broad_missed_global_vs_failing = +0.3225
  broad_tw_vs_failing = -0.0066
```

So the semantic packet layer improved containment, but every tested rule paid
for that with more missed broad escalation.

## Best Reading

Two distinct lessons survived:

1. The semantic layer is worth keeping.
   - Typed contradiction packets clearly improved local containment.

2. The tested promotion licenses were too strict.
   - They treated broad-shift evidence as if it needed more promotion than this
     harness could reliably supply.

## Best Candidate By Objective

If the objective is best local containment:

```text
semantic_cluster_promote
```

If the objective is best overall reward while still cutting false-global
substantially:

```text
same_turn_multi_signal_only
```

Neither is a complete new winner.

## Conclusion

The semantic packet layer should stay.

But the current packet escalation rules are not yet the final propagation
boundary. The right conclusion is not "semantic typing failed." The right
conclusion is:

```text
typed contradiction semantics helped local restraint,
but broad-shift licensing still needs a better trigger.
```

## Next Step

The clean next step is to stop asking the packet layer to do everything with
one hard promotion rule.

Best next experiment:

- keep typed contradiction packets
- use `same_turn_multi_signal_only` as the practical base
- add one narrow broad-shift booster that is not just a rolling window union

Most plausible booster:

```text
same-turn packet pair
+ one recent supporting packet from either predicate class
+ one bounded follow-through window
```

That would preserve the key semantic gain:

```text
do not smear unrelated turns into fake broad evidence
```

while giving broad shifts a little more recall than the current strict packet
rules.
