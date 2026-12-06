# Propagation Policy Experiment

Date: 2026-04-23

Files:

- `experiments/regime_state/propagation_policy_experiment.py`
- `experiments/regime_state/propagation_policy_audit.py`
- `experiments/regime_state/propagation_policy_results.json`
- `experiments/regime_state/propagation_policy_audit_results.json`

## Question

The correction-targeting stress test left one unresolved question:

```text
When is correction local, and when is it evidence of a broad regime change?
```

This experiment tested propagation policies instead of fixed local/global choices.

## Arms

```text
baseline_factored
always_local_targeted
always_global_update
local_then_global_after_persistent_correction
local_then_global_after_multi_channel_correction
```

Fixed escalation rules:

- `persistent_correction`:
  `2` consecutive turns with any correction/reask signal -> `3`-turn global update window
- `multi_channel_correction`:
  same-turn reask+correction, or both signal types within the last `3` turns -> `3`-turn global update window

No threshold tuning occurred after the run.

## Stress Scenarios

```text
framing_only_shift
postprocess_only_shift
dual_signal_shift
context_memory_decoy_shift
noisy_dual_signal_shift
```

Fixed config:

- `n_seeds = 40`
- `n_turns = 500`
- `window = 50`
- target scale fixed at `1.35`
- global scale fixed at `1.35`
- global window fixed at `3`
- no cherry-picking
- no fine-tuning

## Audit Result

```text
integrity_pass=True

local_then_global_after_persistent_correction    pass=False
local_then_global_after_multi_channel_correction pass=True
```

Aggregate summary:

```text
persistent:
  tw_vs_baseline = +0.0101
  tw_vs_local    = +0.0036
  tw_vs_global   = -0.0087
  global_rate_vs_global = -0.1739

multi-channel:
  tw_vs_baseline = +0.0119
  tw_vs_local    = +0.0054
  tw_vs_global   = -0.0069
  global_rate_vs_global = -0.1590
```

## Why Multi-Channel Passed

The multi-channel policy cleared the full gate:

- beats baseline overall
- beats always-local overall
- stays close to always-global
- no late-recovery regression
- not harmful on decoy shift
- uses less global propagation than global control on decoy
- beats always-local on dual and noisy-dual shifts
- not materially worse than always-local on single-signal shifts

Gate breakdown:

```text
overall_tw_beats_baseline     = True
overall_tw_beats_local        = True
overall_tw_close_to_global    = True
no_late_recovery_regression   = True
decoy_not_harmful             = True
decoy_less_global_than_global = True
dual_shift_beats_local        = True
noisy_dual_beats_local        = True
framing_not_worse_than_local  = True
postprocess_not_worse_than_local = True
```

Persistent-only missed one key condition:

```text
overall_tw_beats_local = False
```

So persistence alone helps, but not enough. Cross-channel evidence is the stronger escalation trigger.

## Scenario-Level Interpretation

Multi-channel policy versus always-local:

```text
framing_only_shift         = -0.0025
postprocess_only_shift     = -0.0064
dual_signal_shift          = +0.0233
context_memory_decoy_shift = +0.0016
noisy_dual_signal_shift    = +0.0109
```

This is the key pattern:

- On single-signal shifts, it is roughly as good as always-local.
- On dual and noisy-dual shifts, it is clearly better than always-local.
- On the decoy shift, it does not collapse into global overreaction.

It also uses substantially less global propagation than the always-global control:

```text
context_memory_decoy_shift global_rate_vs_global = -0.1912
aggregate global_rate_vs_global                  = -0.1590
```

So the winning policy is not "go global fast." It is:

```text
stay local unless multiple channels support escalation
```

## Updated Silence Logic

This is the strongest structural result so far.

The live silence primitive is no longer:

```text
silence = always local non-propagation
```

It is now:

```text
silence = default local containment of correction pressure,
          with permission to propagate only under multi-channel evidence
```

That is a much better fit to the deeper problem. The harmful failure was never just wrongness. It was uncontrolled spread of contradiction. This policy gives a clean rule for when spread is allowed.

## What This Means

The project now has a more defensible structural claim:

```text
Contradiction should not propagate globally unless evidence appears across
multiple channels or across a broader local window.
```

This is stronger than the earlier generic budget and stronger than always-local targeting.

## Next Step

The next clean experiment should keep the multi-channel propagation policy fixed and test whether escalation should be triggered by:

- simultaneous multi-channel evidence only
- rolling-window multi-channel evidence
- multi-channel evidence plus persistence

But do not tune scales first. The policy logic is now more important than the scale.
