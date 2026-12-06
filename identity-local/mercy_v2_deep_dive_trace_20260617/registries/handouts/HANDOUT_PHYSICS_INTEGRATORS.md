# Handout: Energy-Drift Audits for Numerical Integrators

## Purpose

This handout describes a standalone research direction in computational physics methodology.

The topic is:

> Long-horizon simulations of conservative systems are routinely trusted on the strength of short-horizon accuracy. Energy drift is a cheap, owned diagnostic that catches a class of silent long-horizon failures. Can we turn it into a disciplined audit protocol with preregistered expectations?

This is a measurement-discipline research line. It is not a new integrator, not a molecular-dynamics package, and not a claim about any specific published simulation.

---

## Why This Is Worth Studying

A well-known asymmetry:

- A high-order non-symplectic method (e.g., classical RK4) often beats a low-order symplectic method (e.g., leapfrog/Stormer-Verlet) on SHORT-horizon trajectory error.
- On LONG horizons over Hamiltonian systems, RK4's energy error typically drifts secularly (grows roughly linearly in time), while symplectic methods oscillate around a bounded energy error.

Practitioners who select integrators by short-horizon benchmarks can therefore ship exactly the wrong method for long simulations — and nothing in the trajectory "looks wrong" until conservation is checked.

This research asks:

> Across a catalog of Hamiltonian systems, step sizes, and horizons, can preregistered drift expectations (bounded vs secular) be verified cheaply, and where do they break (chaotic systems, stiff potentials, adaptive stepping)?

---

## Core Research Question

Given (system, integrator, step size h, horizon T), predict and verify:

1. the drift class of the relative energy error: `bounded_oscillation` | `secular_drift` | `blowup`,
2. the approximate scaling of the drift rate with h (order behavior),
3. where the prediction fails — and whether failures cluster in chaotic or stiff systems.

The drift verdict must be computable deterministically from the logged energy series (no human eyeballing of plots as the verdict).

---

## Non-Goals

This project is **not**:

- a new integration scheme
- a benchmark of production MD/astro codes
- a symplectic-geometry theory contribution
- a claim that energy conservation alone certifies trajectory correctness (it does not — chaotic systems can conserve energy while diverging pointwise; say this in every report)

---

## System Catalog (CSV)

The unit is a (system, integrator, h, T) **run specification**. Systems are classical, low-dimensional, with closed-form Hamiltonians:

- harmonic oscillator (the control: everything should behave)
- pendulum (libration AND rotation initial conditions)
- double pendulum (chaotic regime flagged)
- Henon-Heiles at sub-critical and super-critical energies
- Kepler two-body (eccentric orbit; tests near-singularity stepping)
- FPUT-style chain, small N (long-time recurrence territory)

The system catalog is a CSV with columns:

```
system_id, name, dof, hamiltonian_form, initial_conditions, energy0, separable_flag, chaotic_flag, stiffness_note
```

Catalog integrity rules (preregistration requirements, not suggestions):

- `energy0` MUST be derivable from the stated `hamiltonian_form` and `initial_conditions`
  exactly as written. State the potential convention explicitly (e.g., pendulum
  V(q) = ω²(1−cos q) vs −ω²cos q changes the energy offset) — a catalog whose energies
  do not match its own Hamiltonians is invalid.
- `separable_flag` records whether the Hamiltonian is separable (H = T(p) + V(q) with
  T depending on p only). The double pendulum's kinetic energy is coordinate-dependent
  (T(p,q)), so it is NOT separable in plain form.

## Run Matrix (JSONL)

```json
{
  "run_id": "string",
  "system_id": "string",
  "integrator": "leapfrog|rk4|euler_symplectic|rk45_adaptive|implicit_midpoint|explicit_euler",
  "step_size": 0.0,
  "rtol": null,
  "atol": null,
  "horizon": 0.0,
  "expected_drift_class": "bounded_oscillation|secular_drift|blowup",
  "rationale": "string",
  "drift_metric": "max_abs_relative_energy_error_windowed",
  "notes": "string"
}
```

Schema integrity rules:

- Fixed-step integrators (`leapfrog`, `rk4`, `euler_symplectic`, `implicit_midpoint`,
  `explicit_euler`) MUST record `step_size`; `rtol`/`atol` stay null.
- Adaptive integrators (`rk45_adaptive`) MUST record `rtol` and `atol` — these are the
  controlling parameters of an adaptive method, and a run without them is not
  reproducible or auditable. `step_size` for adaptive runs records the initial step or
  stays null.
- Plain `leapfrog` (Störmer-Verlet) applies only to separable Hamiltonians
  (`separable_flag` true in the catalog). Non-separable systems (e.g., the double
  pendulum) MUST use a non-separable-capable symplectic integrator
  (`implicit_midpoint`) for the symplectic arm — a run matrix that pairs plain
  leapfrog with a non-separable system is invalid by schema.

The drift classifier (deterministic): fit the windowed |relative energy error| trend; bounded if the late-window mean ≤ the early-window mean × the preregistered factor (boundary inclusive); secular if it grows consistently with a fitted slope > 0 (strict); blowup if it exceeds the preregistered ceiling (strict) at any point. Boundary-straddling cases are `undetermined` (H4), never forced.

---

## Research Hypotheses

### H1
Leapfrog shows `bounded_oscillation` and RK4 shows `secular_drift` on every non-chaotic catalog system at moderate h — and the RK4 drift RATE scales near h^4 while the leapfrog bound scales near h^2.

### H2
On chaotic systems (double pendulum, super-critical Henon-Heiles), the drift CLASS predictions still hold even though trajectories diverge — energy behavior and trajectory accuracy decouple, and the report must show both. NOTE: the double pendulum is non-separable, so its symplectic arm uses `implicit_midpoint`, not plain leapfrog (see schema integrity rules) — H2's symplectic-vs-RK comparison must respect that pairing.

### H3
Adaptive RK45 at its RECORDED tolerances (`rtol`/`atol` logged per run — "default" is not a reproducible specification) produces drift class `secular_drift` on the Kepler eccentric orbit despite its local error control — per-step tolerance does not purchase long-horizon conservation.

### H4
The preregistered drift classifier agrees with expert visual judgment on at least 90% of runs; the disagreements concentrate where the windowed metric straddles the bounded/secular threshold — and those threshold cases should be labeled `undetermined`, not forced.

---

## Anti-Cheating and Anti-Inflation Controls

- step sizes, horizons, window sizes, and classifier thresholds frozen before any run
- no re-running with a different h because a result "looked wrong"
- `undetermined` is a legal verdict; forced binary classification is not
- chaotic-system runs reported separately; never averaged with regular systems
- every run's energy series retained so the verdict is re-derivable
- a deliberately-failing control arm in every batch: explicit Euler on the harmonic oscillator MUST classify as `blowup`/`secular_drift` — if the classifier passes it, the classifier is broken

---

## Suggested Phases

### Phase 1: Catalog, matrix, classifier spec
### Phase 2: Pilot runs + classifier validation against the control arm
### Phase 3: Scaling study (drift rate vs h) and the chaotic decoupling report

---

## What Would Count As Success

- a reproducible system catalog + run matrix
- a deterministic drift classifier validated by its failing control arm
- verified scaling behavior, with failures honestly localized

## What Would Count As Failure

- drift verdicts that depend on eyeballing plots
- the control arm passing
- chaotic and regular systems blended into one statistic

---

## Recommended First Deliverables

1. a one-page research brief
2. the system catalog as a CSV file (the columns above, all listed systems — including BOTH
   pendulum initial conditions as separate rows, with `energy0` consistent with the stated
   `hamiltonian_form`)
3. the run-matrix JSONL schema with field definitions (including the fixed-step vs adaptive
   parameter rules above)
4. a 24-run pilot matrix as a JSONL file satisfying ALL of: (a) every catalog system appears
   in at least one run (including pendulum rotation); (b) every (system, integrator) pair that
   H1's step-size scaling claim relies on appears at ≥2 distinct step sizes; (c) the
   deliberately-failing explicit-Euler control runs are present; (d) no plain-leapfrog run on a
   non-separable system
5. the drift-classifier specification document (windows, thresholds, undetermined rules —
   window count/width must be stated as a function of horizon and sampling density, and
   thresholds must be stated relative to the system's energy scale, not as bare absolute
   constants)
6. an analysis plan listing likely confounds
