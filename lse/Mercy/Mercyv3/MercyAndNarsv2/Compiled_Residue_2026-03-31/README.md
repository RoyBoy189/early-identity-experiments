# Residue Bundle Summary

Compiled on `2026-03-31 13:14:45 -05:00`.

This folder collects the current residue-related implementation, direct integration points, supporting tests, and planning docs from `MercyAndNarsv2`.

## Scope

This bundle is about the Claire/Mercy **residue** metric:

- residue as "suppressed counterfactual candidate residue"
- `trace` as a deprecated alias for the same metric

This bundle is **not** about the older Mercy Bayesian `eligibility trace` concept in `bayesian_engine.py`. That is a different subsystem with different meaning.

## What Is Active Right Now

The active code path is:

1. [code/claire_interface.py](./code/claire_interface.py)
   - config exposes `enable_residue` at original source line `198`
   - deprecated alias `enable_trace` is normalized in `__post_init__` at original source line `206`
2. [code/mercy_core_hybrid.py](./code/mercy_core_hybrid.py)
   - `process_claire_response()` computes residue after candidate verification/selection
   - original source lines:
     - residue branch starts at `1058`
     - `compute_residue(...)` call at `1070`
     - result returns both `"residue"` and `"trace"` keys at `1081-1082` and `1095-1096`
3. [code/residue_metrics.py](./code/residue_metrics.py)
   - the actual active implementation
   - original source lines:
     - `ResidueConfig` at `13`
     - `ResidueResult` at `23`
     - `ResidueAccumulator` at `32`
     - `compute_candidate_utility()` at `47`
     - `compute_residue()` at `63`
     - deprecated aliases at `121-124`
4. [code/trace_metrics.py](./code/trace_metrics.py)
   - compatibility shim only
   - re-exports from `residue_metrics.py`

## What The Active Implementation Computes

`compute_residue()` currently returns five values through `ResidueResult`:

- `regret`
- `suppressed_best`
- `rejected_mass`
- `utility_var`
- `utility_entropy`

`ResidueAccumulator` currently keeps EMA values for:

- `regret_ema`
- `rejected_mass_ema`

`compute_candidate_utility()` is a simplified heuristic over Claire signals:

- positive weight on `cr`
- penalties based on positive `gap_log`
- penalty on `nov`

The current integration path in `mercy_core_hybrid.py`:

- computes one utility per candidate from `candidate.signal_bundle`
- computes edit cost from `len(results[selected_idx].modifications)`
- calls `compute_residue(utilities, selected_idx, edit_cost=edit_cost)`
- does **not** pass Claire gates
- does **not** pass proposal weights

That means `rejected_mass`, `utility_var`, and `utility_entropy` are currently computed from a uniform gated distribution in the real integration path unless some caller uses `compute_residue()` directly with custom `gates`.

## What Exists In Spec But Is Not In Active Module

[plans/Residue.txt](./plans/Residue.txt) is broader than the active module.

Important spec sections:

- per-step definition at original source line `82`
- half-life computation at original source line `157`
- feedback loop at original source line `208`
- implementation status table at original source line `313`

Planned but not in `code/residue_metrics.py` today:

- rolling-window `HalfLifeEstimator`
- persistence alerts
- feedback-loop gate adjustment
- temperature adjustment
- mode-geometry gap
- mode-regret tracking
- use of base proposal weights `pi_{t,i}`

## Working Baseline

The passing test-backed baseline in this bundle is:

- [tests/test_residue_metrics.py](./tests/test_residue_metrics.py)
- [tests/test_residue_integration.py](./tests/test_residue_integration.py)
- [tests/test_trace_standalone.py](./tests/test_trace_standalone.py)

The standalone file is important:

- it contains a **prototype/spec validation** version of `HalfLifeEstimator`
- it also includes `compute_gate_adjustment()` and `compute_temp_adjustment()`
- it is **not** imported by the active runtime path

So it should be treated as a validated prototype/test harness, not as live production code.

## Known Gaps And Risks

1. The active module is simpler than the spec.
   - half-life and feedback logic live only in the standalone test harness and plan docs

2. The live integration ignores Claire gates.
   - `compute_residue()` supports `gates`, but `mercy_core_hybrid.py` does not pass them

3. Base proposal weights are not represented.
   - the spec defines `w_{t,i} = g_{t,i} * pi_{t,i}`, but active code only uses gates

4. Tie handling is brittle.
   - `suppressed_best = 1 if selected_idx != utilities.index(u_max) else 0`
   - if multiple candidates tie for max utility and Mercy selects a non-first max, it will still mark `suppressed_best = 1`

5. `selected_idx` is not bounds-checked in `compute_residue()`.
   - bad indices will raise

6. Utility is intentionally narrow.
   - active utility only uses `cr`, `gap_log`, and `nov`
   - the richer `Residue.txt` framing mentions broader signals and mode structure

7. `trace` is only an alias.
   - current result dictionaries expose both `"residue"` and `"trace"` for compatibility
   - there is no separate trace object anymore

## Bundle Contents

### Code

- [code/residue_metrics.py](./code/residue_metrics.py)
- [code/trace_metrics.py](./code/trace_metrics.py)
- [code/claire_interface.py](./code/claire_interface.py)
- [code/mercy_core_hybrid.py](./code/mercy_core_hybrid.py)

### Tests

- [tests/test_residue_metrics.py](./tests/test_residue_metrics.py)
- [tests/test_residue_integration.py](./tests/test_residue_integration.py)
- [tests/test_trace_standalone.py](./tests/test_trace_standalone.py)

### Plans

- [plans/Residue.txt](./plans/Residue.txt)
- [plans/Trace_Test_Plan.md](./plans/Trace_Test_Plan.md)

### Validation

- [VALIDATION.md](./VALIDATION.md)

## Recommended Reading Order

1. [plans/Residue.txt](./plans/Residue.txt)
2. [code/residue_metrics.py](./code/residue_metrics.py)
3. [code/mercy_core_hybrid.py](./code/mercy_core_hybrid.py)
4. [tests/test_residue_integration.py](./tests/test_residue_integration.py)
5. [tests/test_trace_standalone.py](./tests/test_trace_standalone.py)

That order shows the intended theory first, then the active implementation, then how it is actually wired, then what is validated today.
