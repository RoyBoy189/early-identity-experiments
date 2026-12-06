# Handout: Rollout-Horizon Prediction for Learned Dynamics Models

## Purpose

This handout describes a standalone research direction at the intersection of dynamical systems and machine learning evaluation.

The topic is:

> A learned model of a dynamical system can have excellent one-step error and still produce rollouts that explode after k steps. Can the usable rollout horizon be PREDICTED from measurable properties of the system and the learned model, instead of discovered by disappointment?

This is an evaluation-methodology research line. It is not a new architecture, not a forecasting product, and not a chaos-theory contribution.

---

## Why This Is Worth Studying

The standard failure: a surrogate model is trained on trajectory data, reports tiny one-step MSE, and is then rolled out autoregressively. Errors compound. For systems with sensitive dependence (positive largest Lyapunov exponent), error growth is roughly exponential with a rate the LEARNED model partially inherits from the TRUE system — but the inheritance is imperfect, and the gap between true and learned error-growth rates is exactly what current evaluation practice fails to measure.

One-step metrics systematically over-promise. Rollout metrics without horizon-stratification under-inform. The missing object is a calibrated map:

> (system properties, model properties, noise level) → expected usable horizon.

---

## Core Research Question

Given a true system with known largest Lyapunov exponent λ, a learned surrogate, and a tolerance ε, predict:

1. the usable horizon k*(ε): the rollout length at which trajectory error first exceeds ε,
2. whether the simple chaos-bound estimate k ≈ (1/λ) · ln(ε / δ₀) — with δ₀ the one-step error — is an over- or under-estimate for learned models, and by how much,
3. which measurable model property (one-step error, error on the attractor vs off it, Jacobian spectral mismatch) best predicts the residual.

---

## Non-Goals

This project is **not**:

- a new sequence-model architecture
- a weather/finance forecasting claim
- a theory of generalization
- a reservoir-computing or edge-of-chaos manifesto

The benchmark systems are LOW-DIMENSIONAL CLASSICS with known ground truth. Scaling to learned PDEs is out of scope until the low-dimensional story is honest.

---

## System Benchmark (JSONL)

The unit is a **system entry** with known dynamics and a preregistered chaos label:

- logistic map across parameter values (periodic, edge, chaotic)
- Henon map (canonical chaotic; plus a periodic parameter point as control)
- Lorenz-63 (classic λ ≈ 0.9), plus a stable-regime parameter point
- Rossler (mildly chaotic — low λ contrast with Lorenz)
- damped driven pendulum (periodic AND chaotic parameter points)
- a pure linear system (the must-be-easy control)

```json
{
  "system_id": "string",
  "family": "logistic|henon|lorenz63|rossler|driven_pendulum|linear",
  "dim": 0,
  "params": {},
  "lyapunov_sign": "negative|zero|positive",
  "lyapunov_estimate": 0.0,
  "regime_label": "stable|periodic|edge|chaotic",
  "trajectory_spec": {"n_train": 0, "n_test": 0, "dt": 0.0, "noise_std": 0.0, "seed": 0},
  "expected_difficulty": "easy|moderate|hard",
  "rationale": "string"
}
```

Ground-truth λ values: use published reference values where they exist (cite them in the catalog), and standard Benettin-style numerical estimation for parameter points without references. Implementation caution for later phases: NumPy provides no built-in Lyapunov routine — the protocol should reference numpy's lyapunov_spectrum function only if it actually exists in the pinned version, and otherwise specify the Benettin algorithm explicitly. Verify before depending on it.

---

## Research Hypotheses

### H1
For positive-λ systems, log(rollout error) grows linearly in k with a fitted rate within a factor of 2 of the TRUE λ for well-trained surrogates — the learned model inherits the true instability, and k*(ε) is predictable from λ and δ₀ alone to first order.

### H2
The chaos-bound estimate systematically OVER-predicts the usable horizon for learned models (true k* is shorter), because off-attractor error — which one-step metrics never see — re-injects perturbations larger than δ₀.

### H3
For periodic and stable systems (λ ≤ 0), one-step error is a sufficient horizon predictor and the elaborate machinery adds nothing — the method should DECLINE to be interesting there, and the report must say so.

### H4
Jacobian spectral mismatch between true and learned models predicts the residual error in H1's fit better than one-step MSE does — i.e., the right second feature is geometric, not pointwise.

---

## Anti-Cheating and Anti-Inflation Controls

- chaos labels and λ estimates frozen BEFORE any surrogate is trained
- ε, δ₀ definitions, and the horizon-crossing rule frozen in the protocol
- no dropping systems where the surrogate trains poorly — poor training is data
- stable/periodic controls reported alongside chaotic systems, never hidden
- the linear system is the deliberately-easy arm: if the pipeline cannot predict ITS horizon, nothing downstream is trustworthy
- one fitted relationship per regime; no pooled fit across regime labels
- undetermined is legal: a system whose surrogate never reaches the training-quality floor is excluded WITH ITS EXCLUSION REPORTED

---

## Suggested Phases

### Phase 1: Benchmark and protocol
- freeze the system catalog (with λ references), the trajectory specs, and the horizon-crossing rule

### Phase 2: Surrogate training + rollout measurement
- small models only (the point is evaluation, not capability)

### Phase 3: Horizon-prediction study
- score H1-H4; report regime-resolved

---

## What Would Count As Success

- a frozen system benchmark with citable/reproducible λ ground truth
- measured rollout-error growth rates compared against true λ, per regime
- a calibrated horizon predictor with honest residuals, validated on the controls

## What Would Count As Failure

- chaos labels adjusted after training results
- pooled statistics across regimes
- the linear control failing and the study proceeding anyway
- horizon claims without the ε and δ₀ that define them

---

## Recommended First Deliverables

1. a one-page research brief
2. a frozen failure-mode taxonomy for learned-dynamics rollouts (off-attractor drift, phase slip, energy inflation, collapse-to-fixed-point, ...)
3. the JSONL system-benchmark schema with field definitions
4. a 20-system pilot benchmark as a JSONL file, covering every family and all three lyapunov_sign values, controls included
5. the rollout-horizon protocol document (ε, δ₀, crossing rule, training-quality floor)
6. a small validation script that checks every benchmark row has the required fields and allowed label values, printing a pass/fail summary
