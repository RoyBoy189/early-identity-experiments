# Clustering and C5: What We Actually Found

## Why this note exists

Recent runs showed that our previous "2-structure" explanation was too shallow. The current system is not just a simple two-bucket split; it has multiple interacting structures that matter for behavior and for interpretation.

This document captures what the code is doing now, what we discovered, and what we can test instead of C5.

## What "clustering" currently means in this project

There are two different clustering ideas in the codebase:

1. **Runtime regime clustering** (in `organism_wrapper.py`)
2. **Analysis-time table-role clustering** (in `rigorous_inverse (1).mjs`)

They are related but not the same.

## 1) Runtime regime clustering (actual online mechanism)

In `CouplingGraph`, each full decision vector becomes a regime node:

- Regime ID is `tuple(decisions)` across all 6 decisions.
- Nodes store recent fitness history and a stability score.
- Edges represent transitions between regimes over turns.
- Visit counts track recurrence.

This is not a hard 2-cluster model. It is a **dynamic graph over potentially many regimes**.

What it currently controls:

- It does **not** directly index Q-table state.
- It **does** indirectly affect behavior via epsilon adaptation:
  - high stability + high visits -> lower exploration
  - recent transition -> higher exploration

So the graph is now operational (not just cosmetic), but still an indirect controller.

## 2) Analysis-time clustering in inverse experiments

In `rigorous_inverse (1).mjs`, we manually partition decision tables into:

- **Anticipator**: framing, augment, memory
- **Responder**: context, gate, postprocess

This is a role-based analytical cluster, used to compare CV behavior under:

- semantic inverse pairs
- arbitrary inverse pairs
- random pairs

Important: this partition is an **analysis lens**, not a runtime learned cluster assignment.

## What we discovered (reframed)

### A) The model is not "2-structure only"

The practical structure is:

- 6 decision dimensions (separate Q-tables)
- 5 feedback-state bins
- optional local conditioning on previous decision
- dynamic regime graph over joint decision tuples
- analysis-time role clusters (Anticipator/Responder)

So we should talk about a **multi-structure adaptive system**, not a binary architecture.

### B) Why C5 failed in audit

C5 = "conditioning downstream decisions on upstream action helps."

In our audit, C5 was not supported because simulated user preferences were mostly independent across decision dimensions. If rewards are separable, local conditioning adds little or no signal.

That is a meaningful negative result, not necessarily a bug.

### C) Current limitation

Conditioning is local (`decision i` conditioned on `decision i-1`), while the graph tracks global regime transitions. We therefore have a mismatch:

- global coupling is tracked
- local coupling is learned

This can hide true cross-table dependencies.

## What to use instead of C5 (practical alternatives)

Below are alternatives ordered from easiest to harder implementation.

## Option A (easiest): Graph-aware state for Q-tables

Replace/augment current state (`prev_feedback bin`) with lightweight graph features:

- current node stability bucket
- visit-count bucket
- transition flag (recently switched regime or not)

Why it may work better than C5:

- Uses the global structure we already compute.
- Avoids assuming a single upstream decision is the only dependency.

Cost:

- Low code change, minimal compute overhead.

## Option B: Contextual bandit per decision with shared feature vector

Each decision table becomes a contextual bandit with features:

- feedback bin
- graph stats
- selected upstream actions (not just immediate previous one)
- route confidence metrics

Why this can beat C5:

- Learns smooth interactions without full combinatorial Q-table explosion.

Cost:

- Moderate implementation, still tractable.

## Option C: Pairwise interaction model (factorized coupling)

Instead of strict sequential conditioning, model pairwise interactions:

- score(action_i) = base_i + sum_j interaction(i,j,action_i,action_j)

This approximates cross-decision coupling without full joint action table.

Why useful:

- Captures non-local dependency (e.g., framing with postprocess) directly.

Cost:

- Moderate/high; needs careful regularization and logging.

## Option D: Mixture-of-policies (latent regime experts)

Train small policy heads for distinct latent regimes; a gating function chooses mixture weights from graph/feedback context.

Why useful:

- Handles non-stationary users and phase changes better than a single monolithic table.

Cost:

- Higher complexity and validation burden.

## Option E: Thompson/Bayesian exploration controller

Keep current decision model, but replace fixed epsilon logic with uncertainty-aware exploration (e.g., Thompson-style sampling per decision).

Why useful:

- More principled adaptation under sparse feedback.

Cost:

- Moderate.

## Suggested next experiment sequence

1. Implement Option A first (fastest signal test).
2. Benchmark against current observable+conditioning baseline on same seeds/users.
3. If gains are small, move to Option B.
4. Only then consider Option C/D.

Success criteria:

- improved late bundled reward vs baseline
- faster post-shift recovery
- lower route disagreement without quality loss
- stable performance across user types (not only one profile)

## Bottom line

The key discovery is that our system behavior comes from a **layered adaptive structure**, not a single "2-structure" mechanism. C5 failing does not invalidate the framework; it shows that local upstream conditioning is not the right dependency model for our current user/task assumptions.

The best immediate replacement is graph-aware state conditioning (Option A), then contextual bandits with shared features (Option B).

