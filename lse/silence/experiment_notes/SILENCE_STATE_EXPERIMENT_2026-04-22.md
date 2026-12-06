# Silence-State Experiment Note

Date: `2026-04-22`

## Purpose

This experiment compared three candidate control directions against local baselines:

- `residue_only`
- `composite_signal`
- `composite_budgeted`

Reference arms:

- `baseline_factored`
- `c5_local_conditioning`

Files:

- [silence_state_experiment.py](/E:/LSE/experiments/regime_state/silence_state_experiment.py:1)
- [silence_state_results.json](/E:/LSE/experiments/regime_state/silence_state_results.json:1)
- [silence_state_audit.py](/E:/LSE/experiments/regime_state/silence_state_audit.py:1)
- [silence_state_audit_results.json](/E:/LSE/experiments/regime_state/silence_state_audit_results.json:1)

## What Was Measured

The new arms were intended to test:

1. whether `residue` alone can act as a useful control state
2. whether a broader silence state beats residue alone
3. whether a NARS-like budget mechanism helps beyond the composite signal

The composite state used:

- residue
- off-diagonal flow
- policy disagreement
- low-confidence ratio
- observable correction / reask pressure
- recent transition flag

The budgeted arm added a simple NARS-like mechanism:

- `priority = risk`
- `durability = EMA(priority)`
- `budget = decay + replenish + spend`
- spend only on persistent high-priority states

## Result

The first pass did **not** justify replacing simpler controllers with the richer silence state.

Aggregate late-reward deltas from the audit:

- `residue_minus_baseline_mean = +0.00111`
- `composite_minus_baseline_mean = +0.00084`
- `budgeted_minus_baseline_mean = +0.00049`
- `composite_minus_residue_mean = -0.00027`
- `budgeted_minus_composite_mean = -0.00035`

Audit gate:

- `residue_pass = false`
- `composite_pass = false`
- `budgeted_pass = false`

Shift recovery also stayed below baseline:

- baseline: `+0.474`
- residue: `+0.441`
- composite: `+0.439`
- budgeted: `+0.447`

## What Survived

The richer controllers did reduce internal risk-style telemetry:

- composite and budgeted arms reduced persistence relative to residue-only
- composite sharply reduced `L3` routing frequency relative to residue-only
- budgeted reintroduced some higher-priority routing, but only sparingly

The budget mechanism was active but conservative:

- intervention rate was roughly `0.5%` to `1.1%` depending on user
- average budget spend stayed very small

So the NARS-like budget mechanism did something real, but not enough to win on task reward in this environment.

## Current Read

The best current interpretation is:

- `residue` remains a weak but non-zero signal
- the current composite state is probably over-damping or flattening useful adaptation
- a NARS-like budget mechanism is more promising as a **resource allocator** than as a direct route to better reward

That means the most interesting surviving NARS mechanics are still:

- priority
- durability / persistence
- bounded spending on intervention

The least supported mechanic here is:

- broad composite risk as a direct replacement for simpler local control

## Next Best Step

Do not widen the controller again yet.

Run one narrower follow-up:

1. keep the same fixed benchmark
2. compare `residue_only` vs `budget_only` vs `residue + budget`
3. measure whether the budget helps only in transition periods rather than across the full run

That would test whether the useful NARS contribution is really budgeted attention, not richer signal aggregation.
