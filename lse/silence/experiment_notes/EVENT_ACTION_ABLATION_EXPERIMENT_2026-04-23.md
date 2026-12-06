# Event-Action Ablation Experiment

Date: 2026-04-23

Files:

- `experiments/regime_state/event_action_ablation_experiment.py`
- `experiments/regime_state/event_action_ablation_audit.py`
- `experiments/regime_state/event_action_ablation_results.json`
- `experiments/regime_state/event_action_ablation_audit_results.json`

## Question

The previous `transition_budget_only` experiment failed because it collapsed too many instability signals into one generic budget-spend action. This experiment tested the next hypothesis:

```text
structural event -> event type -> bounded action
```

instead of:

```text
structural event -> generic budget spend
```

## Arms

Reference arms:

- `baseline_factored`
- `always_budget`

Event-action arms:

- `memory_guard_only`: low groundedness/churn weakens only the memory-update dimension.
- `undefined_probe_only`: undefined/low-confidence policy gets one bounded probe/search window.
- `correction_targeted_only`: correction/reask strengthens only the implicated decision dimension.
- `transition_recover_only`: actual transition/oscillation gets bounded recovery/search.

## Run

```powershell
python E:\LSE\experiments\regime_state\event_action_ablation_experiment.py
python E:\LSE\experiments\regime_state\event_action_ablation_audit.py
```

Fixed config:

- `n_seeds = 40`
- `n_turns = 500`
- `window = 50`
- users: `tech_expert`, `casual_learner`, `explorer`, `impatient_pro`
- arms fixed before the full run
- no fine-tuning during the full run
- no cherry-picking

## Audit Result

```text
integrity_pass=True
```

Only one arm passed the candidate rule:

```text
correction_targeted_only pass=True
```

Audit summary:

```text
memory_guard_only            pass=False  tw_base=-0.0153  tw_always=-0.0198  late_base=+0.0004  late_always=+0.0030
undefined_probe_only         pass=False  tw_base=+0.0041  tw_always=-0.0004  late_base=-0.0004  late_always=+0.0022
correction_targeted_only     pass=True   tw_base=+0.0166  tw_always=+0.0121  late_base=+0.0009  late_always=+0.0035
transition_recover_only      pass=False  tw_base=-0.0006  tw_always=-0.0051  late_base=-0.0077  late_always=-0.0050
```

## Main Finding

`correction_targeted_only` is the first silence/budget variant in this line that produced a clean positive audit signal.

It improved the shift transition window against both references:

```text
transition_window_vs_baseline mean = +0.0166
transition_window_vs_always   mean = +0.0121
positive_rate_vs_baseline     = 0.750
positive_rate_vs_always       = 0.725
```

It did not create a late-session regression:

```text
late_vs_baseline mean = +0.0009
late_vs_always   mean = +0.0035
```

It also did not intervene on stable turns:

```text
stable_intervention_vs_always mean = +0.0000
```

## Arm Interpretations

### memory_guard_only

Result: failed.

It preserved late reward but damaged transition recovery:

```text
transition_window_vs_baseline = -0.0153
late_recovery_vs_baseline     = -0.0997
```

It also over-activated:

```text
intervention_vs_always        = +0.8276
stable_intervention_vs_always = +0.6687
```

Interpretation: memory guard is not automatically safe. In this harness, weakening memory updates during broad instability blocked useful adaptation. If memory silence survives, it needs a narrower trigger than low groundedness/churn.

### undefined_probe_only

Result: safe but not strong enough.

It was conservative:

```text
intervention_vs_always = -0.0836
```

It had no late regression:

```text
late_vs_baseline = -0.0004
late_vs_always   = +0.0022
```

But it did not pass transition-window improvement:

```text
transition_window_vs_baseline = +0.0041
positive_rate                 = 0.475
```

Interpretation: undefined probing may be useful as a supporting action, but it is not sufficient as the main silence primitive in this task.

### correction_targeted_only

Result: passed.

This is the strongest current candidate. The important feature is not "more budget"; it is localizing the response to the implicated failure dimension.

Interpretation: for the current silence line, the best live primitive is:

```text
When the user corrects or reasks, do not globally reflect or recover.
Target the corrected surface and update only that channel.
```

This matches the structural-suffering framing better than generic silence: the system detects a localized conflict with user feedback and narrows adaptation instead of smoothing over it.

### transition_recover_only

Result: failed.

It overfired almost everywhere:

```text
intervention_vs_always        = +0.8631
stable_intervention_vs_always = +0.9077
```

It also regressed late reward:

```text
late_vs_baseline = -0.0077
late_vs_always   = -0.0050
```

Interpretation: "transition happened, recover harder" is still too blunt. It repeats the failure of the generic transition-budget controller.

## Updated Silence Logic

The viable model is now narrower:

```text
silence = bounded refusal to make a global update when the evidence points to a local failure
```

The strongest form found so far is not quietness, abstention, or generic reflection. It is localized non-global adaptation:

```text
correction/reask -> target implicated decision/channel -> avoid global recovery
```

This should be treated as the next live silence primitive.

## Next Step

The next experiment should focus on `correction_targeted_only`, but without threshold tuning:

- test it on held-out shift scenarios
- separate reask-targeting from correction-targeting
- measure whether it reduces repeated corrections
- compare targeted update against global reflection and against no update

Do not revive memory guard or transition recovery yet. Both failed because they acted too broadly during instability.
