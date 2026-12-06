# Transition-Budget Experiment Note

Date: 2026-04-23

Files:

- `experiments/regime_state/transition_budget_experiment.py`
- `experiments/regime_state/transition_budget_audit.py`
- `experiments/regime_state/transition_budget_results.json`
- `experiments/regime_state/transition_budget_audit_results.json`

## Question

Does a NARS/Mercy-shaped budget work better when budget spending is restricted to structural transition events instead of running as an always-on controller?

Compared arms:

- `baseline_factored`
- `always_budget`
- `transition_budget_only`

The transition-only arm could spend only on structural events:

- regime transition
- correction/reask pressure
- undefined or low-confidence policy state
- low groundedness paired with transition, correction, or low confidence
- oscillation/churn
- conflict proxy

This was intended to test the MercyAndNarsv2 read: budget should allocate bounded recovery after instability, not become a global controller.

## Run

```powershell
python E:\LSE\experiments\regime_state\transition_budget_experiment.py
python E:\LSE\experiments\regime_state\transition_budget_audit.py
```

Fixed config:

- `n_seeds = 40`
- `n_turns = 500`
- `window = 50`
- users: `tech_expert`, `casual_learner`, `explorer`, `impatient_pro`
- no fine-tuning during the full run
- no cherry-picking

## Main Result

The audit failed.

```text
integrity_pass=True
overall_pass=False
baseline_window=False
beats_always_window=False
no_late_base=False
stable_int_ok=True
```

Shift-window deltas:

```text
transition_minus_baseline_transition_window_mean = -0.0167
transition_minus_always_transition_window_mean   = -0.0212
transition_minus_baseline_phase2_early_mean      = -0.0115
transition_minus_always_phase2_early_mean        = -0.0267
transition_minus_baseline_late_recovery_mean     = -0.0091
transition_minus_always_late_recovery_mean       = +0.0113
```

Late-session aggregate:

```text
transition_minus_baseline_late_mean = -0.0011
transition_minus_always_late_mean   = +0.0015
```

So the transition-only arm was roughly neutral globally, slightly better than always-budget late, but worse during the actual transition window.

## Telemetry

Stable-turn overintervention was not the problem. Both always-budget and transition-only had effectively zero stable-turn intervention.

The real problem was over-spending during unstable/transition periods.

Session intervention rates:

```text
always_budget:          0.115 to 0.150
transition_budget_only: 0.383 to 0.432
```

Shift transition-window intervention:

```text
baseline_factored:      0.000
always_budget:          0.344
transition_budget_only: 0.796
```

Shift transition-window risk and budget spend:

```text
always_budget:          risk=0.548, budget_spent=0.132
transition_budget_only: risk=0.688, budget_spent=0.289
```

The transition-only arm did not fail because it intervened on stable turns. It failed because its structural trigger set was too broad during instability, causing too much intervention exactly when adaptation needed to stay flexible.

## Interpretation

The experiment supports a sharper conclusion than the previous budget-isolation result:

Budget should not be a single spend signal attached to all structural events.

The MercyAndNarsv2 mechanics need to be split by action type:

- `transition` can justify bounded recovery/search.
- `undefined_policy` can justify one verification/probe pass.
- `low_groundedness` should usually delay consolidation, not increase exploration.
- `correction` should target the corrected dimension/source, not trigger broad recovery.
- `oscillation` should pause writes or narrow updates, not simply spend more budget.

This means the current "transition budget" abstraction is still too coarse. It collapses different silence meanings into one budget-spend action. That repeats the historical mistake the silence lineage warned against.

## What This Does To The Silence Logic

The viable silence model is no longer:

```text
structural event -> budget spend -> reflective/adaptive intervention
```

The better model is:

```text
structural event -> event type -> bounded action
```

Where possible bounded actions are:

- `VERIFY_EXACT`
- `CLARIFY_SCOPE`
- `DEFER_UNKNOWN`
- `DELAY_MEMORY_WRITE`
- `REFLECT_ONCE`
- `TARGETED_UPDATE`

Budget should limit frequency and duration after the action is selected. It should not decide that every structural event gets the same intervention.

## Next Experiment

Do not tune the thresholds on `transition_budget_only` yet. The failed audit is informative.

The next cleaner experiment is an event-action ablation:

- `transition_recover_only`: spend only on actual regime transition or oscillation.
- `memory_guard_only`: low groundedness only reduces update/write strength; it does not increase exploration.
- `undefined_probe_only`: undefined/low-confidence state gets one bounded probe.
- `correction_targeted_only`: correction/reask targets the implicated decision dimension only.

Success condition should be action-specific:

- transition recovery improves `phase2_early` or `transition_window_reward`
- memory guard reduces harmful update churn without lowering late reward
- undefined probe improves recovery without high intervention rate
- correction targeting improves late reward after correction pressure without broad budget spend

This preserves the useful NARS/Mercy idea: bounded resources matter. It rejects the failed version: one generic budget spend for all instability.
