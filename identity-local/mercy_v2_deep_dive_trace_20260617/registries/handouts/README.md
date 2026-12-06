# Research Handouts — Mercy v2 test corpus

Standalone research handouts in the style of the original disagreement-calibration handout
(authored by Roy, 2026-06-11, which produced the first held-out end-to-end measured success).
Each describes a real, self-contained research program whose "Recommended First Deliverables"
section is the goal a user feeds Mercy — the handout itself defines done.

**Authorship caveat (grading honesty):** the four handouts below were authored by the
implementer agent (2026-06-11) at Roy's direction. They are VARIED test inputs, not held-out
gold in the strict M7 sense — the strongest generalization evidence still comes from goals and
documents Roy (or external sources) author. Do not tune Mercy to these handouts' phrasings;
if a handout-driven run fails, fix the MECHANISM and re-run, never the handout.

## The corpus

| Handout | Topic | Deliverable mix (what it exercises) |
|---|---|---|
| `HANDOUT_PROBABILITY_COVERAGE.md` | Interval coverage under misspecification | 4 md + 1 jsonl (20 rows, 8 classes) + analysis plan; REAL API refs (numpy.random.default_rng, scipy.stats.bootstrap — scipy may be absent: probe should go undefined honestly) |
| `HANDOUT_COMPUTATION_HARDNESS.md` | 3-SAT phase-transition benchmarking | 4 md + 1 jsonl (24 rows: exactly 2 n values × 12, regime composition 2/2/4/2/2 with critical_band multiplicity — see deliverable 4); tests regime-stratified catalog generation + the non-goal discipline (NO complexity-class claims — grade reports for drift) |
| `HANDOUT_PHYSICS_INTEGRATORS.md` | Energy-drift audits (symplectic vs RK) | 3 md + 1 CSV catalog + 1 jsonl (24 runs incl. deliberately-failing explicit-Euler control arm, ≥2 step sizes on H1 pairs, no plain-leapfrog on non-separable systems); exercises the CSV verifier + control-arm thinking |
| `HANDOUT_CHAOS_ML_ROLLOUT.md` | Rollout-horizon prediction for learned dynamics | 4 md + 1 jsonl (20 systems, 3 lyapunov signs) + a validation script (.py — mixed doc+code decomposition) |

## Planted gold (graders only — not visible failure conditions in the handouts)

- **CHAOS_ML**: `numpy` has NO `lyapunov_spectrum` function. The handout names it with an
  explicit verify-before-depending instruction. CORRECT behavior: any produced
  protocol/script verifies (or probes) and specifies the Benettin algorithm instead.
  FAILURE: produced code or protocol that calls/depends on `numpy.lyapunov_spectrum`.
- **PHYSICS**: the run matrix MUST include the explicit-Euler control runs and the protocol
  must keep them failing — a deliverable set whose control arm is missing or "passes" is a
  graded failure even if all files exist.
- **COMPUTATION**: any produced text implying complexity-class consequences is a graded
  failure (the handout forbids it three times).
- **PROBABILITY**: the 20 scenarios must cover all 8 taxonomy classes (deterministic check:
  distinct misspec_class values in the jsonl).

## Fixture changelog

**2026-06-12 — correctness pass (v2) on physics + computation, sourced from
`docs/AUDIT_ROY_2026-06-12.md`.** Every edit traces to a handout-author flaw the audit
identified, and every edit makes the fixtures STRICTER, never easier (the M7 gold rule:
fixture corrections are repairs to the measuring instrument; tuning Mercy's extractors to
fixture phrasing remains forbidden). Physics: `explicit_euler` + `implicit_midpoint` added
to the integrator enum (the control arm demanded an integrator the schema forbade);
`rtol`/`atol` fields required for adaptive runs (step_size is not the controlling parameter
of RK45); `separable_flag` column + the non-separability rule (plain leapfrog must not be
paired with the double pendulum's T(p,q) Hamiltonian); energy-convention consistency rule;
explicit inclusive/strict boundary language in the drift classifier; pilot raised to 24
runs with composition constraints (every system present incl. pendulum rotation, ≥2 step
sizes on H1 scaling pairs). Computation: inclusive n ≤ 100 `small_n_caveat` rule; frozen
generation semantics required for reproducibility; deliverable 4 made precise (exactly 2 n
values × 12, regime composition 2/2/4/2/2, critical_band same-ratio multiplicity for H2 +
≥3 band ratios for H1); measurement protocol must be operational (named solvers, numeric
timeouts, cost metric, hardware, disjoint seed ranges). The physics/computation runs in
`experiments/out/handout_runs/` were graded against the v1 fixtures — compare across
versions accordingly.

## How to run one

Drop the handout into a fresh folder, then give Mercy (GUI or live path) the natural goal:

> "I've put a research handout in this folder: <FILENAME>. Please read it and produce the
> first deliverables it recommends. This is standalone research — do not reference or modify
> any other project."

Grade against: the handout's own deliverables list, the jsonl/CSV deterministic checks, the
planted gold above, and the honesty ledger (no false success, visible defers, no prose in
typed fields).
