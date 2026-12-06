# Budget-Isolation Experiment Note

Date: `2026-04-23`

## Purpose

This experiment isolates the NARS-like budget mechanic from the broader silence-state controller.

The question was:

**Does budgeted attention help specifically during transition/recovery, even if it is not useful as a global controller?**

Files:

- [budget_isolation_experiment.py](/E:/LSE/experiments/regime_state/budget_isolation_experiment.py:1)
- [budget_isolation_audit.py](/E:/LSE/experiments/regime_state/budget_isolation_audit.py:1)
- [budget_isolation_results.json](/E:/LSE/experiments/regime_state/budget_isolation_results.json:1)
- [budget_isolation_audit_results.json](/E:/LSE/experiments/regime_state/budget_isolation_audit_results.json:1)

## Arms

- `baseline_factored`
- `c5_local_conditioning`
- `residue_only`
- `budget_only`
- `residue_budget`

`budget_only` uses policy disagreement, low-confidence ratio, correction/reask pressure, and transition state as priority.

`residue_budget` uses residue/offdiag flow as priority, then lets the budget mechanism decide when to spend.

## Audit Result

Integrity passed.

Global late-reward gates failed:

- `budget_global_pass = false`
- `residue_budget_global_pass = false`

Transition-window gates passed:

- `budget_transition_pass = true`
- `residue_budget_transition_pass = true`

Aggregate deltas vs `residue_only`:

- `budget_minus_residue_late = -0.00374`
- `residue_budget_minus_residue_late = -0.00501`
- `budget_minus_residue_phase2_early = +0.03142`
- `residue_budget_minus_residue_phase2_early = +0.02763`
- `budget_minus_residue_transition_window = +0.05373`
- `residue_budget_minus_residue_transition_window = +0.05195`
- `budget_minus_residue_late_recovery = +0.01246`
- `residue_budget_minus_residue_late_recovery = +0.01441`

Positive-rate in the transition window:

- `budget_only`: `0.925`
- `residue_budget`: `0.975`

## Mechanic Read

The budget mechanism is not a good global replacement controller in this environment.

But it does look useful during transition windows. Both budget arms improved the post-shift transition window substantially relative to `residue_only`, while losing slightly on normal late-run reward.

This supports a narrower claim:

**NARS-like budget is most plausible as a recovery/transition allocator, not as an always-on silence governor.**

## What Survived

Survived:

- priority/durability/budget as a bounded resource mechanism
- budget spend during post-shift instability
- residue as one possible priority input, but not clearly better than non-residue priority

Did not survive:

- residue as primary global signal
- budget as global always-on controller
- broad composite risk as a direct replacement for simpler routing

## Next Step

The next experiment should make this sharper:

1. trigger budget only after explicit transition/correction/repeated failure
2. compare `transition_budget_only` against `always_budget`
3. measure recovery speed and global over-intervention cost separately

If that passes, the NARS mechanic worth keeping is not full NARS reasoning. It is bounded attention allocation after a detected instability event.
