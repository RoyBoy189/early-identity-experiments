# Phoenix Theorem Alignment Audit v1

Written: 2026-05-20  
Status: draft audit note

Companion files:
- [foundational_theorems_reference.md.pdf](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/foundational_theorems_reference.md.pdf)
- [GGA_V4_ARCHITECTURE.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/GGA_V4_ARCHITECTURE.md)
- [NEXUS_ARCHITECTURE_SPEC.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/NEXUS_ARCHITECTURE_SPEC.md)
- [phoenix_typed_structural_surfaces_v2.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_typed_structural_surfaces_v2.md)
- [phoenix_factor_state_compiler_v1.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_factor_state_compiler_v1.md)
- [phoenix_factor_state_compiler_replay_experiment_2026-05-20.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_factor_state_compiler_replay_experiment_2026-05-20.md)
- [phoenix_factor_state_compiler_extended_replay_experiment_2026-05-20.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_factor_state_compiler_extended_replay_experiment_2026-05-20.md)
- [phoenix_factor_state_compiler_seam_fixture_registry_v2_2026-05-20.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_factor_state_compiler_seam_fixture_registry_v2_2026-05-20.md)

## Why this document exists

Phoenix has now converged on:

- compiled typed surfaces
- factor-first witness outputs
- external joint-state compilation
- external closure operations
- Kairos-owned release authority

That architecture already looks much closer to the old theorem line than to the
earlier packet / tuple framing.

So the right question is no longer:

> "can the foundational theorems inspire Phoenix?"

It is:

> "where does current Phoenix satisfy A1-A8, and where does it still violate
> them?"

This note answers that question directly.

## Scope

This audit is about the current Phase A Phoenix stack:

- `WitnessSurfaceV1`
- `IntraPhoenixSurfaceV1`
- `ExternalAgentHandoffSurfaceV1`
- `WitnessFactorPayloadV1`
- `JointStateV1`
- the factor-state compiler
- Kairos closure-op arbitration

It is not a claim about all older Mercy/Mari/GGA runtime lines.

## Theorem quick map

From [foundational_theorems_reference.md.pdf](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/foundational_theorems_reference.md.pdf):

- `A1`: one thing per field
- `A2`: each module must read the field it actually needs
- `A3`: structure must be designed explicitly, not hoped for
- `A4`: training reward does not prove compositional generalization
- `A5`: freeze neighbors while recalibrating dependent parts
- `A6`: entangled decisions need joint access
- `A7`: learning must avoid poison and wrong-positive reinforcement
- `A8`: factorized feedback is the difference between feasible and infeasible

## Executive summary

Current Phoenix is mostly aligned with `A1-A3` and directionally aligned with
`A4`, `A5`, and `A8`.

The main unresolved theorem problem is `A6`.

That is exactly where the current policy seam lives:

- `reopen` and `revise` are genuinely joint decisions
- they require factor state + requested act + closure-op authority
- the current live action law and current factor compiler still disagree there

The theorem line therefore supports:

- typed structural surfaces
- factor-first witness emission
- external compilation
- strict authority separation

And it argues against:

- tuple-first witness authority
- prose handoff as the canonical machine interface
- retraining the witness before the action seam is settled

## Per-theorem audit

### `A1` Factored Codes

Rule:

> one thing per field

### Phoenix status

Mostly satisfied.

Evidence:

- [phoenix_typed_structural_surfaces_v2.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_typed_structural_surfaces_v2.md) explicitly freezes separate surfaces by consumer authority
- [phoenix_factor_state_compiler_v1.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_factor_state_compiler_v1.md) moves the witness to `WitnessFactorPayloadV1` rather than one packed tuple class

Why this matters:

- `WitnessSurfaceV1` is a theorem-compliant pre-decision struct
- `IntraPhoenixSurfaceV1` is a theorem-compliant internal coordination struct
- `ExternalAgentHandoffSurfaceV1` is a theorem-compliant redacted transfer struct

Residual issue:

- the current factor compiler still couples two functions:
  - state compilation
  - action policy selection

That is not an `A1` failure at the field level, but it is still an
architectural conflation.

Verdict:

`A1 = PASS with one remaining module split to clean up`

### `A2` Alignment

Rule:

> each module must read the field it actually needs

### Phoenix status

Partially satisfied.

Evidence:

- surface separation in [phoenix_typed_structural_surfaces_v2.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_typed_structural_surfaces_v2.md) is explicitly based on consumer authority
- the witness does not read Kairos-only closure-op results
- external handoff is derived from internal handoff instead of sharing the same trust surface

Why this is good:

- witness reads witness-visible pre-decision state
- Kairos reads richer post-decision state and closure-op results
- external agents read redacted state rather than reconstructing from prose

Residual issue:

- the current `DEFER` vs `HOLD_CLARIFY` seam suggests not every downstream
  policy consumer is reading exactly the same aligned state interpretation
- the live runtime and the current factor compiler are not yet aligned on what
  some mixed states mean

Verdict:

`A2 = PARTIAL`

### `A3` No Free Compositionality

Rule:

> structure must be designed, not hoped for

### Phoenix status

Strongly satisfied.

Evidence:

- Phoenix moved from loose packets and prose summaries to compiled surfaces in
  [phoenix_typed_structural_surfaces_v2.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_typed_structural_surfaces_v2.md)
- Phoenix moved from tuple-first witness emission to factor-first witness
  emission in [phoenix_factor_state_compiler_v1.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_factor_state_compiler_v1.md)
- closure authority was moved into deterministic operations
  (`verify_reopen`, `resolve_winner`) instead of being inferred from surface
  phrasing

This is probably the theorem set's strongest validation of current Phoenix.

Verdict:

`A3 = PASS`

### `A4` Reward Non-Identifiability

Rule:

> training success does not prove compositional generalization

### Phoenix status

Directionally aligned but not finished.

Evidence:

- Kaggle witness runs are strong, but they do not by themselves prove novel
  factor-combination generalization
- factor-compiler replay work already showed that tuple-level success and
  action-level success are not the same thing

Why this matters now:

- good witness metrics do not settle the action law
- good factor replay on teacher state does not settle model-emitted factor
  robustness under novel joint states

What Phoenix is already doing right:

- seam fixtures are frozen
- closure-op-enriched replay exists
- model-emitted hybrid replay exists

What is still missing:

- a stronger held-out battery over novel factor bundles and novel handoff
  compositions once the action seam is settled

Verdict:

`A4 = PARTIAL but on the right path`

### `A5` Stable Reference Frames

Rule:

> freeze neighbors during recalibration

### Phoenix status

Currently the main sequencing law Phoenix should follow.

Why:

- if the witness contract changes while the action law changes while the factor
  compiler changes, it becomes impossible to know what actually improved

Current implication:

- the witness output contract should stay stable for now
- the action seam should be adjudicated before more witness training

This is exactly what the current evidence supports:

- hybrid model-emitted replay is already usable
- closure-op-enriched action replay is the unstable layer

Verdict:

`A5 = OPEN but operationally clear`

### `A6` Entanglement

Rule:

> joint decisions need joint access

### Phoenix status

This is the main unresolved theorem failure.

Evidence:

- requested-act-only replay achieved `0.822757` alignment
- closure-op-enriched replay dropped to `0.731947`
- mismatch families concentrate around:
  - `promotion=hold` with `assert / revise / reopen`
  - `pressure_coherence=hold` with `suspend`
  - `anchor_scope + grounding + promotion` cases currently splitting `DEFER`
    and `HOLD_CLARIFY`
- seam fixtures were frozen in
  [phoenix_factor_state_compiler_seam_fixture_registry_v2_2026-05-20.md](C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/experiments/out/phoenix_factor_state_compiler_seam_fixture_registry_v2_2026-05-20.md)

Interpretation:

Phoenix is still partly trying to decide entangled actions from a state
compiler that is too close to a local rule reducer.

`reopen` and `revise` are not pure factor-local actions.

They need joint access to:

- `JointStateV1`
- `requested_act`
- closure-op results
- sometimes ledger-backed prior state

This is the clean theorem argument for splitting:

- factor compiler
- Kairos action policy

Verdict:

`A6 = PRIMARY OPEN ISSUE`

### `A7` Learning Poison / Wrong-Non-Positive

Rule:

> bad actions must not accumulate positive value

### Phoenix status

Only partially applicable today, because Phoenix is not yet doing online RL in
the current witness stack.

Still, the theorem matters in two ways:

1. if Phoenix later adds online adaptation, failure must be negative, not
   neutral
2. current deterministic gates already embody the same spirit:
   denied closure ops block release rather than silently permitting it

Practical read:

- `A7` is not the main architecture blocker right now
- but it should stay a hard rule for any future adaptive loop

Verdict:

`A7 = DEFERRED BUT IMPORTANT`

### `A8` Feedback Factorization

Rule:

> per-axis / per-module feedback makes learning feasible

### Phoenix status

Mostly satisfied conceptually.

Evidence:

- closure families are explicit
- semantic heads are explicit
- factor-first witness output is explicit
- telemetry surfaces are separated from witness input surfaces

This is theorem-consistent because Phoenix is no longer trying to cram:

- truth
- boundary
- pressure
- promotion
- final action

into one opaque label.

Residual issue:

- the compiler/action seam still needs a clean per-seam adjudication source of
  truth

Verdict:

`A8 = PASS at representation level, OPEN at action-policy level`

## What the theorem line says Phoenix should do next

The theorem set does not suggest more witness inventiveness.

It suggests stricter policy settlement.

### 1. Split state compilation from action policy explicitly

Phoenix should formalize:

- `WitnessFactorPayloadV1 -> JointStateV1`
- `JointStateV1 + requested_act + closure_op_results -> action`

This is the direct `A1/A6` cleanup.

### 2. Build a normative seam adjudication registry

Not another broad replay first.

A small, hand-authored registry for the currently disputed seam families:

- `promotion=hold` with `assert / revise / reopen`
- `pressure_coherence=hold` with `suspend`
- `anchor_scope + grounding + promotion` cases splitting `DEFER` and
  `HOLD_CLARIFY`

This is the direct `A2/A6` cleanup.

### 3. Keep witness training frozen until the seam law is settled

This is the direct `A5` consequence.

The model side is already good enough to expose the downstream disagreement.
More training now would blur the source of error.

### 4. After adjudication, rerun three audits

- requested-act-only replay
- closure-op-enriched replay
- hybrid model-emitted replay

This is the direct `A4` consequence.

## Bottom line

The foundational theorems do help Phoenix.

Not by replacing the new architecture, but by clarifying that the new
architecture is mostly right and by showing exactly where it is still weak.

The biggest theorem-level conclusion is:

> Phoenix's current main problem is not typed communication failure.
> It is unresolved joint-action arbitration at the Kairos seam.

So the theorem-aligned next move is:

1. settle the seam law
2. keep the witness contract frozen while doing it
3. only then decide whether more witness training is needed

That is the cleanest reading of `A1-A8` on the current Phoenix stack.
