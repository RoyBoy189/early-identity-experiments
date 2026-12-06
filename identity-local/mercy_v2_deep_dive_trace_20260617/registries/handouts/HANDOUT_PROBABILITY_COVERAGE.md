# Handout: Interval Coverage Under Model Misspecification

## Purpose

This handout describes a standalone research direction in applied probability.

The topic is:

> When a model is misspecified, how badly do its nominal confidence intervals miss their advertised coverage — and can we predict the miss from properties of the misspecification?

This is a general statistics research line. It is not an agent architecture, not a benchmark of any existing software system, and not a theory-of-everything claim.

---

## Why This Is Worth Studying

Practitioners report "90% intervals" constantly. Real coverage is routinely something else, because:

- the fitted family does not contain the data-generating process,
- the noise model is wrong (heavy tails fit as Gaussian),
- dependence is ignored (autocorrelated data treated as i.i.d.),
- the asymptotic regime has not arrived (small n),
- selection happened before inference (the winner's curse).

The damage is quiet: an interval that covers 70% of the time while claiming 90% looks identical to an honest one on any single dataset.

This research asks:

> Can we map misspecification type and severity to expected coverage error, and identify which interval-construction methods degrade gracefully?

---

## Core Research Question

Given a data-generating process P, a (possibly wrong) fitted family Q, a sample size n, and an interval method M, predict:

1. the true coverage of M's nominal 90% interval,
2. the direction of the miss (over- or under-coverage),
3. which method family (analytic / bootstrap / Bayesian credible) degrades least for that misspecification class.

---

## Non-Goals

This project is **not**:

- a new inference framework
- a claim that any method is universally best
- a deep-learning uncertainty paper
- a philosophical argument about Bayes vs frequentism
- a software product

Do not let the scenario catalog drift into a generic stats homework set. Every scenario must encode a NAMED misspecification class.

---

## Misspecification Taxonomy (v1 candidates)

1. `tail_mismatch` — data heavy-tailed (t with low df), model Gaussian
2. `dependence_ignored` — AR(1) data, i.i.d. model
3. `variance_structure` — heteroscedastic data, homoscedastic model
4. `support_mismatch` — bounded data, unbounded model
5. `mixture_collapsed` — two-component data, one-component model
6. `small_n_asymptotics` — correct family, n too small for the CLT-based interval
7. `selection_before_inference` — max of k estimates, naive interval
8. `discretization_ignored` — counts modeled as continuous

The taxonomy must stay narrower than "all model error." Each class needs a deterministic data generator and a deterministic fitting recipe.

---

## Benchmark Object

The unit is a **scenario**, not a dataset. Each scenario fixes:

- the data generator (family + parameters + seed discipline)
- the fitted family
- the sample size n
- the interval method (analytic | basic bootstrap | percentile bootstrap | Bayesian credible with stated prior)
- the target quantity (mean, quantile, or regression coefficient)
- the misspecification class from the taxonomy
- the expected qualitative outcome (over / under / approximately nominal), with one sentence of reasoning

True coverage is then ESTIMATED by Monte Carlo (many replications of the scenario), which makes the gold reproducible from the spec alone.

## Proposed JSONL Scenario Schema

```json
{
  "scenario_id": "string",
  "misspec_class": "tail_mismatch|dependence_ignored|variance_structure|support_mismatch|mixture_collapsed|small_n_asymptotics|selection_before_inference|discretization_ignored",
  "generator": {"family": "string", "params": {}, "seed_rule": "string"},
  "fitted_family": "string",
  "n": 0,
  "target": "mean|quantile|coefficient",
  "interval_method": "analytic|bootstrap_basic|bootstrap_percentile|bayes_credible",
  "nominal_coverage": 0.9,
  "expected_direction": "over|under|nominal",
  "rationale": "string",
  "notes": "string"
}
```

Implementation note for later phases: replications should use a seeded generator (`numpy.random.default_rng`) so every scenario is exactly reproducible; bootstrap comparisons can use `scipy.stats.bootstrap` where SciPy is available.

---

## Research Hypotheses

### H1
Under-coverage is the dominant failure mode for `tail_mismatch` and `dependence_ignored`, and the miss grows with the severity parameter (df of the t; AR coefficient), not just its presence.

### H2
Percentile bootstrap degrades more gracefully than analytic intervals under `variance_structure`, but NOT under `dependence_ignored`, where all i.i.d.-resampling methods fail together.

### H3
For `small_n_asymptotics`, the ordering of methods at n=20 is not predictive of the ordering at n=200 — method rankings are regime-dependent, and reporting a single ranking is misleading.

### H4
`selection_before_inference` produces the largest coverage errors in the catalog at every n, and no method in scope repairs it without explicit selection adjustment.

---

## Anti-Cheating and Anti-Inflation Controls

- no dropping scenarios whose results are inconvenient
- no tuning generator parameters after seeing coverage results
- expected_direction is preregistered per scenario BEFORE any Monte Carlo runs; wrong predictions are reported as wrong, not edited
- no averaging coverage across misspecification classes into one number
- replication counts fixed in the protocol before running
- undetermined stays undetermined: a scenario whose Monte Carlo is too noisy at the fixed budget is labeled inconclusive, not rounded

---

## Suggested Phases

### Phase 1: Catalog and protocol
- freeze the taxonomy and scenario schema
- author the pilot scenario catalog
- freeze the Monte Carlo protocol (replication count, seed discipline, what gets logged)

### Phase 2: Pilot runs
- run the catalog, report coverage per scenario with uncertainty on the coverage estimate itself

### Phase 3: Prediction
- test whether (misspec_class, severity, n, method) predicts coverage error out of sample

---

## What Would Count As Success

- a frozen misspecification taxonomy with deterministic generators
- a reproducible scenario catalog whose gold (true coverage) is recomputable from specs
- preregistered directional predictions, scored honestly
- evidence that some classes are predictably dangerous while others are benign

## What Would Count As Failure

- scenarios too vague to reproduce
- coverage estimates too noisy at the preregistered budget
- the catalog quietly becoming a textbook exercise set with no taxonomy discipline

---

## Recommended First Deliverables

1. a one-page research brief
2. a frozen misspecification taxonomy v1
3. the JSONL scenario schema with field definitions
4. a 20-scenario pilot catalog as a JSONL file, covering every taxonomy class at least once
5. the Monte Carlo protocol document (replications, seeds, logging)
6. an analysis plan listing likely confounds
