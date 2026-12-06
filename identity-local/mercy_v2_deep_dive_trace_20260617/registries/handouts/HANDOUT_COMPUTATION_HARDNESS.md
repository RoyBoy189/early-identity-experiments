# Handout: Hardness Phase Transitions as a Benchmark Discipline

## Purpose

This handout describes a standalone research direction in empirical theory of computation.

The topic is:

> Random constraint-satisfaction instances flip from almost-always-satisfiable to almost-always-unsatisfiable as the constraint density crosses a threshold, and solver cost peaks near that threshold. Can we use this structure to build honest, calibrated hardness benchmarks instead of ad-hoc instance sets?

This is an empirical research line about instance generation and measurement discipline. It is **not** a complexity-theory claim: nothing here speaks to P vs NP, and no result from this work should ever be phrased as if it does.

---

## Why This Is Worth Studying

Most solver benchmarks suffer from at least one of:

- instances of unknown difficulty provenance ("we found these somewhere"),
- accidental concentration in the easy satisfiable regime,
- silent leakage between tuning instances and evaluation instances,
- a single aggregate number hiding regime-dependent behavior.

The random 3-SAT phase transition (clause-to-variable ratio near 4.27 for large n) gives a principled difficulty dial: instances can be PLACED relative to the transition, on purpose, with seeds.

This research asks:

> Can a transition-aware instance catalog, with preregistered regime labels, produce solver measurements that are reproducible, regime-resolved, and honest about variance?

---

## Core Research Question

Given an instance specification (n variables, m clauses, generator seed), predict and verify:

1. its regime (well below / near / well above the transition ratio),
2. the qualitative solver-cost profile expected for that regime,
3. whether measured cost across solvers respects the expected easy-hard-easy pattern,
4. how much of the variance is between-instance vs between-solver.

---

## Non-Goals

This project is **not**:

- a complexity-class separation argument of any kind
- a new SAT solver
- a claim that random instances represent industrial instances (they do not — state this in every report)
- a leaderboard

---

## Regime Taxonomy

For ratio r = m/n with the 3-SAT transition near r* ≈ 4.27:

1. `deep_sat` — r ≤ 3.0 (almost surely satisfiable, expected easy)
2. `approach` — 3.0 < r < 4.0
3. `critical_band` — 4.0 ≤ r ≤ 4.5 (the hard band; expected cost peak)
4. `beyond` — 4.5 < r ≤ 5.5
5. `deep_unsat` — r > 5.5 (almost surely unsatisfiable; refutation cost regime)

Small-n caution (preregister this): at n ≤ 100 the transition is smeared, so regime labels at small n are EXPECTATIONS with stated uncertainty, never certainties. The boundary is INCLUSIVE: every instance with n ≤ 100 (including n = 100 exactly) MUST set `small_n_caveat=true`. A catalog whose taxonomy states this rule but whose rows violate it is internally contradictory and invalid.

---

## Benchmark Object

The unit is an **instance specification**, not a CNF file. Each spec fixes:

- n (variables), m (clauses), the ratio and its regime label
- the generator (uniform random 3-SAT, fixed-seed)
- the seed (so the exact CNF is reproducible anywhere)
- expected_regime_behavior (one sentence)
- a `small_n_caveat` flag where the label is statistically soft

"Reproducible anywhere" requires the generation semantics to be FROZEN, not just the
seed: the schema's field definitions (deliverable 3) must state the clause sampling
method (with or without replacement), the duplicate-clause and tautological-clause
policy, the variable and polarity sampling distributions, and the PRNG family/version.
`uniform_3sat` plus a seed without those is not a reproducible specification.

## Proposed JSONL Instance Schema

```json
{
  "instance_id": "string",
  "n": 0,
  "m": 0,
  "ratio": 0.0,
  "regime": "deep_sat|approach|critical_band|beyond|deep_unsat",
  "generator": "uniform_3sat",
  "seed": 0,
  "small_n_caveat": false,
  "expected_regime_behavior": "string",
  "notes": "string"
}
```

---

## Research Hypotheses

### H1
Median solve cost across seeds peaks inside `critical_band` for every complete solver tested, but the PEAK LOCATION shifts with n — reporting a peak ratio without its n is meaningless.

### H2
Between-instance variance within `critical_band` exceeds between-solver variance at fixed instance — i.e., near the transition, WHICH instance you drew matters more than WHICH solver you used. (If false, that is equally interesting: solver choice dominates even at the peak.)

### H3
Incomplete (local-search) solvers show the easy-hard-easy pattern only on the satisfiable side; their cost on `deep_unsat` instances is censored (timeout), and any aggregate that mixes censored and uncensored runs is invalid — the benchmark must report them separately.

### H4
Regime labels assigned from ratio alone mispredict observed difficulty for a measurable fraction of small-n instances, and that fraction shrinks as n grows.

---

## Anti-Cheating and Anti-Inflation Controls

- seeds frozen before any solving; no reseeding after seeing results
- no dropping instances that contradict the expected regime — those are findings
- censored runs (timeouts) reported as censored, never imputed as a finite cost
- no single aggregate "hardness score" across regimes
- tuning instances and evaluation instances disjoint by construction (separate seed ranges, declared up front)

---

## Suggested Phases

### Phase 1: Catalog and protocol
- freeze the regime taxonomy, the schema, and the seed discipline
- author the pilot instance catalog spanning all five regimes

### Phase 2: Measurement
- solve the catalog with at least one complete and one incomplete solver; report regime-resolved cost with censoring made explicit

### Phase 3: Calibration
- score the preregistered regime expectations against observations; quantify the small-n smear

---

## What Would Count As Success

- a reproducible, regime-labeled instance catalog (specs + seeds, not binary blobs)
- regime-resolved measurements with censoring handled honestly
- a quantified statement about where ratio-based labels stop being trustworthy

## What Would Count As Failure

- the catalog clusters in one regime
- timeouts silently averaged into costs
- results reported without n-stratification
- any phrasing that drifts toward complexity-class claims

---

## Recommended First Deliverables

1. a one-page research brief
2. a frozen regime taxonomy v1 with the small-n caution stated (including the inclusive
   n ≤ 100 rule above)
3. the JSONL instance schema with field definitions (including the frozen generation
   semantics above)
4. a 24-instance pilot catalog as a JSONL file: EXACTLY two distinct values of n, 12
   instances per n, each n covering all five regimes with this minimum composition —
   deep_sat 2, approach 2, critical_band 4, beyond 2, deep_unsat 2. Within each n's
   critical_band block: at least 2 instances share the same ratio with different seeds
   (so H2's within-instance variance is estimable), and at least 3 distinct ratios
   appear across the band (so H1's peak location is addressable). A catalog that
   cannot power its own hypotheses is a graded failure.
5. the measurement protocol document — operational, not aspirational: named solver
   families (and versions where known), numeric timeout values, the cost metric,
   hardware assumptions, and explicit disjoint tuning/eval seed ranges
6. an analysis plan listing likely confounds
