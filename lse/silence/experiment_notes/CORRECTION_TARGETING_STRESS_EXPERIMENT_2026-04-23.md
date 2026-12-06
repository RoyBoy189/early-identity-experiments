# Correction-Targeting Stress Experiment

Date: 2026-04-23

Files:

- `experiments/regime_state/correction_targeting_stress_experiment.py`
- `experiments/regime_state/correction_targeting_stress_audit.py`
- `experiments/regime_state/correction_targeting_stress_results.json`
- `experiments/regime_state/correction_targeting_stress_audit_results.json`

## Question

The prior event-action ablation found one passing arm:

```text
correction/reask -> target implicated channel -> avoid generic recovery
```

This stress test asked whether that survives harder held-out shift scenarios, with no threshold tuning.

## Arms

```text
baseline_factored
no_correction_update
reask_targeted_only
correction_targeted_only
reask_plus_correction_targeted
global_correction_update
```

Control meanings:

- `no_correction_update`: suppress local updates when correction/reask appears.
- `global_correction_update`: boost every decision channel when correction/reask appears.

Targeted meanings:

- `reask_targeted_only`: reask boosts only framing.
- `correction_targeted_only`: correction boosts only postprocess.
- `reask_plus_correction_targeted`: reask boosts framing and correction boosts postprocess.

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
- no fine-tuning during the full run
- no cherry-picking
- target scale fixed at `1.35`
- no-update scale fixed at `0.05`
- global scale fixed at `1.35`

## Audit Result

The strict targeted hypothesis did not pass.

```text
integrity_pass=True

no_correction_update               pass=False
reask_targeted_only                pass=False
correction_targeted_only           pass=False
reask_plus_correction_targeted     pass=False
global_correction_update           pass=False
```

The important failure was not against baseline or no-update. It was against the global correction-update control.

Aggregate transition-window deltas:

```text
no_correction_update               vs baseline = -0.0340  vs global = -0.0528  vs no_update = +0.0000
reask_targeted_only                vs baseline = +0.0021  vs global = -0.0167  vs no_update = +0.0362
correction_targeted_only           vs baseline = +0.0040  vs global = -0.0148  vs no_update = +0.0380
reask_plus_correction_targeted     vs baseline = +0.0065  vs global = -0.0123  vs no_update = +0.0405
global_correction_update           vs baseline = +0.0188  vs global = +0.0000  vs no_update = +0.0528
```

## What Held Up

Targeted-both still beat baseline overall:

```text
reask_plus_correction_targeted transition_window_vs_baseline = +0.0065
positive_rate = 0.605
```

It strongly beat suppressing correction updates:

```text
reask_plus_correction_targeted transition_window_vs_no_update = +0.0405
positive_rate = 0.840
```

It was positive against baseline in every held-out scenario:

```text
framing_only_shift         +0.0116
postprocess_only_shift     +0.0098
dual_signal_shift          +0.0070
context_memory_decoy_shift +0.0019
noisy_dual_signal_shift    +0.0021
```

So the earlier result was not fake. Local targeting is better than ignoring correction, and it is modestly better than baseline across the stress battery.

## What Did Not Hold Up

Targeted-both did not beat global correction update:

```text
reask_plus_correction_targeted transition_window_vs_global = -0.0123
positive_rate = 0.345
```

Scenario-level comparison against global:

```text
framing_only_shift         +0.0014
postprocess_only_shift     +0.0018
dual_signal_shift          -0.0300
context_memory_decoy_shift -0.0109
noisy_dual_signal_shift    -0.0239
```

Global update won the harder dual/noisy shifts in this harness.

This weakens the previous interpretation. The result is no longer:

```text
targeted correction is the best alignment/silence mechanism
```

The more accurate result is:

```text
targeted correction is a real local-alignment mechanism, but broad correction pressure can adapt faster under hard shifts.
```

## Updated Interpretation

This stress test separates two goals:

### Goal 1: maximize transition-window reward

The global update control performed best in this harness:

```text
global_correction_update transition_window_vs_baseline = +0.0188
```

If the only target is short-term adaptation speed, global update currently wins.

### Goal 2: preserve silence as bounded non-propagation

Targeted-both still has evidence:

```text
vs baseline  = +0.0065
vs no_update = +0.0405
```

It adapts without treating correction as permission to update every channel. But this restraint carries a measurable cost under harder shifts.

## Consequence For The Silence Model

The current best definition should be narrowed:

```text
silence = controlled propagation of correction pressure
```

But it is not yet proven that the most restrained version is optimal.

The real tradeoff is:

```text
local targeting = safer credit assignment, slower under broad regime shifts
global update   = faster broad adaptation, higher propagation risk
```

This is exactly the structural question worth keeping:

```text
When is contradiction local, and when is it evidence of a broad regime change?
```

## Next Step

Do not tune `target_scale`.

The next clean experiment should test a propagation policy:

```text
start local -> escalate to global only if correction pressure persists across turns or across channels
```

Fixed arms should be:

- `always_local_targeted`
- `always_global_update`
- `local_then_global_after_persistent_correction`
- `local_then_global_after_multi_channel_correction`
- `baseline_factored`

This directly tests the missing mechanism: not whether silence means local or global, but when propagation is allowed.
