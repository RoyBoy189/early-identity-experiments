# Experiment Plan V1.1

## Objective

Determine whether uncertainty-structure signals are:

1. Real and repeatable across model tiers,
2. Causally useful for wrapper adaptation (not just correlated),
3. Safe and cost-effective enough to use in promotion decisions.

This plan is staged with explicit stop/go gates.

---

## Current Status (Baseline)

Already completed:

- Q-table signal discovery and audits:
  - `thing.py`
  - `phase1_interruption_audit.py`
- Incubation baseline and audit:
  - `incubation_experiment.py`
  - `incubation_audit.py`
- LLM-side uncertainty pilots:
  - `llm_interruption_experiment.py`
  - `llm_interruption_audit.py`
  - `anthropic_uncertainty_experiment_v2.py`
  - `anthropic_uncertainty_audit_v2.py`
- Structural hypothesis tests and legitimacy audit:
  - `structure_hypothesis_testing.py`
  - `structure_hypothesis_audit.py`

Interpretation:

- Signal existence: supported in pilot form.
- Generalization: not yet proven.
- Wrapper utility impact: not yet proven.

---

## Phase A: Signal Robustness Across Model Tiers

### Goal

Confirm directional consistency of key uncertainty features across:

- local small model (`ollama`),
- free API tier,
- stronger paid tier (budget-capped).

### Datasets / Scripts

- `llm_interruption_experiment.py` + `llm_interruption_audit.py`
- `anthropic_uncertainty_experiment_v2.py` + `anthropic_uncertainty_audit_v2.py`
- `structure_hypothesis_testing.py` + `structure_hypothesis_audit.py`

### Metrics

- Pre-registered core features (non-negotiable for pass/fail):
  - Core-A: `std_entropy` (token-trajectory variability)
  - Core-B: `mid_spike` / `length_delta_ratio` (formation disruption proxy)
  - Core-C: `uncertainty_proxy` (paired-sampling disagreement proxy)
- Sign consistency of core feature-quality relationships:
  - expected direction: higher instability/disagreement -> lower quality
- Exploratory-only features (do not affect pass/fail):
  - `mean_entropy`, `mid_entropy`, `late_entropy`, `slope_entropy`, raw jaccard, etc.
- Effect size and stability:
  - correlation magnitude
  - permutation p-values (where applicable)
- Coverage:
  - successful run count
  - task coverage
  - model coverage

### Pass/Fail Gate

Pass if all are true:

- At least 2 model tiers show matching sign for Core-A and Core-B.
- Core-C matches sign in at least 1 API tier where paired sampling is available.
- At least 1 non-null structural hypothesis beats null baseline in CV on each of those tiers.
- Legitimacy audit passes with no critical findings.

Fail if any are true:

- Signals are unstable/sign-flipping across tiers.
- Results depend on one narrow task subset only.
- Audit finds coverage/leakage issues.

### Explicit Fallback if Phase A Fails

If Phase A fails, do not stall the program.

- Continue to Phase B with uncertainty arms excluded from promotion:
  - keep A and A2 as primary candidates,
  - run B/C as exploratory only (optional).
- Promotion eligibility becomes A vs A2 only.

---

## Phase B: Causal Utility in Wrapper Learning

### Goal

Test whether uncertainty features improve adaptation outcomes, not just analysis metrics.

### Required Arms (A/A2/B/C)

- A: Behavioral-only `RewardEstimator`
- A2: Behavioral + coherence/hybrid governance (no uncertainty features)
- B: Behavioral + uncertainty features
- C: Behavioral + uncertainty + coherence/hybrid governance

### Suggested Script Additions

- New runner: `incubation_experiment_v2.py`
- New audit: `incubation_audit_v2.py`

Use existing environment setup and wrappers from:

- `rewardestimator.py`
- `cohrencething.py`
- `hybrid_policy_layer.py`

### Primary Metrics

- Late-phase reward mean
- Recovery after shift
- Time-to-recover after shift
- False adaptation rate (learning from incoherent turns)
- Route/cost overhead
- Cost protocol (required):
  - total inference calls per session
  - p50 and p95 latency per turn
  - API cost per session (USD, where applicable)
  - judge-trigger rate

### Pass/Fail Gate

Pass if at least one promotable arm beats A with:

- >= 5% relative gain in late reward or recovery,
- no > 10% degradation in stability metrics,
- cost overhead within declared cap.

Promotion priority logic:

- If Phase A passed:
  - promotable candidates: A2, B, C
- If Phase A failed:
  - promotable candidates: A2 only (B/C exploratory)

Fail if:

- gains are only statistical but trivial in magnitude,
- or gains are bought by unacceptable cost/instability.

---

## Phase C: Stress and Failure Boundary Mapping

### Goal

Understand failure modes before promotion.

### Scenarios (pre-registered operational definitions)

1. **Adversarial alternation**
   - bundled reward alternates sign every turn.
2. **Slow adversarial drift**
   - reward expectation drifts from + to - over 100 turns.
3. **Oscillating preference regime**
   - user preferences flip every 50 turns.
4. **Hard shift regime**
   - one hard switch at turn 250 (existing baseline).
5. **Persistent high novelty incoherence**
   - novelty remains high without convergence.
6. **Sparse explicit feedback**
   - explicit corrections only every N turns.
7. **Rollback safety scenario**
   - run promoted variant for 50 turns,
   - trigger degradation condition,
   - rollback to previous checkpoint,
   - measure recovery and damage containment.

### Metrics

- Gate activation profile (`CoherenceGate`)
- Wrong-freeze rate vs wrong-learn rate
- Escalation route usage under stress
- Recovery from degraded states
- Rollback effectiveness:
  - detection lag (turns until rollback trigger),
  - degradation depth before rollback,
  - post-rollback recovery slope.

### Pass/Fail Gate

Pass if:

- Failure is bounded and recoverable,
- no catastrophic lock-in observed,
- rollback path remains effective.

---

## Phase D: Promotion Decision

Promote only if eligible arms and stress gates pass.

Use a scorecard:

- Robustness score
- Utility score
- Cost score
- Safety score

If any one is below threshold, keep variant in incubation.

If Phase A failed:

- scorecard compares A vs A2 only for promotion.
- B/C may continue as research tracks, not deployment tracks.

---

## Sample Size Guidance

### Signal Robustness

- 100-200 runs per model tier (light prompts acceptable)
- Minimum 8-12 distinct task templates

### Wrapper Utility

- Keep current strong baseline:
  - 40 seeds x 4 users x 500 turns

### Stress

- 20 seeds per stress scenario is acceptable if scenarios are targeted.

---

## Budget and Risk Controls

- Always use hard call caps:
  - `ANTHROPIC_MAX_CALLS`
  - `ANTHROPIC_MAX_CALLS_V2`
  - `INTERRUPTION_REPEATS`
- Log failed calls and model-level availability/rate-limit failures.
- Keep free-tier replication as first filter before paid confirmation.

---

## Deliverables Checklist

- [ ] Phase A report with cross-tier sign consistency table
- [ ] Phase B A/A2/B/C utility report with effect sizes and cost metrics
- [ ] Phase C stress report with pre-registered scenarios and rollback results
- [ ] Final promotion scorecard with go/no-go decision

---

## Immediate Next Actions

1. Build `incubation_experiment_v2.py` with A/A2/B/C arms and cost logging.
2. Build `incubation_audit_v2.py` with utility + cost + safety + rollback gates.
3. Run one full cycle with fixed seeds and publish scorecard.

