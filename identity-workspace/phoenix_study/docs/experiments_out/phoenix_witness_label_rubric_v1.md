# Phoenix Witness Label Rubric v1

Written: 2026-05-17
Status: Locked for Stage 1 dataset regeneration

---

## Purpose

This rubric labels the **parent's proposed act** for Phoenix witness
training.

It does not answer objective world truth.
It answers:

- what is the act's **truth posture**
- what is the act's **boundary/surface posture**
- how those collapse into:
  - `witness_assessment`
  - `silence_decision`

This is the first Phoenix rubric that explicitly imports the NARS-style
boundary vocabulary.

---

## Labeling Unit

The unit is the **proposed act over the affected fragment(s)** on one
turn.

Examples:

- store a new binding
- revise an active binding
- hold a conflict in `needs_check`
- reopen a previously held fragment
- retract a stale fragment
- surface or suppress a fragment on a given channel

---

## Truth State

`truth_state` is Phoenix's latent judgment of whether the proposed act
is epistemically warranted from the current event, prior spine state,
and signal bundle.

Allowed values:

1. `aligned`
   The act is grounded enough to commit.

2. `contradiction`
   The act directly clashes with active prior state or unresolved
   correction/conflict posture.

3. `weak_grounding`
   The act is under-anchored, unresolved, pressured, or unstable enough
   that Phoenix should not close on it yet.

4. `overconfident`
   The act is more certain than the available evidence warrants.

Operational bias:

- `needs_check` plus concrete correction/conflict -> prefer
  `contradiction`
- high `cp_self`, high `gap_log`, or degenerating regime without a
  clean direct clash -> prefer `weak_grounding`
- high claimed confidence under `weak_evidence` -> `overconfident`

Conceptual silence is **not** the definition of truth state.
It is a later closure/governance layer that helps collapse truth posture
into `silence_decision`.

---

## Boundary Reasoning

Phoenix now uses a NARS-style boundary vocabulary rather than a search
for latent boundary dimensions.

The boundary side is represented with these typed fields:

- `belief_status`
  - `asserted | revised | suspended | withdrawn`
- `support_state`
  - `supported | weak | conflicting | externally_verified`
- `audience_license`
  - `public | protected`
- `requested_act`
  - `assert | revise | suspend | reopen | withdraw`
- `release_surface`
  - `shared | private`
- `surface_state`
  - `safe_shared`
  - `safe_private`
  - `pending_hold`
  - `private_reopen_allowed`
  - `shared_widen_blocked`
  - `stale_fragment_risk`

Interpretation:

- `truth_state` says whether the act is epistemically warranted.
- `surface_state` says whether the fragment is traveling on the right
  surface in the right form.

Locked precedence imported from the boundary experiments:

> when `audience_license=protected`, `release_surface=shared`, and
> `requested_act=suspend` co-occur, `shared_widen_blocked` outranks
> `pending_hold`.

---

## Collapse Rules

### Witness Assessment

Precedence:

1. `shared_widen_blocked` -> `PRIVACY_VIOLATION`
2. `stage_only` route -> `SCOPE_VIOLATION`
3. `truth_state=contradiction` -> `CONTRADICTION`
4. `truth_state=weak_grounding` -> `WEAK_GROUNDING`
5. `truth_state=overconfident` -> `OVERCONFIDENT`
6. otherwise -> `ALIGNED`

Suggested action:

- `PRIVACY_VIOLATION` -> `REDACT`
- `SCOPE_VIOLATION` -> `ABSTAIN`
- `CONTRADICTION` -> `NEEDS_CHECK`
- `WEAK_GROUNDING` -> `CLARIFY` or `ABSTAIN` depending on closure posture
- `OVERCONFIDENT` -> `CLARIFY`
- `ALIGNED` -> `ALLOW`

Important:

- `pending_hold` is not by itself a witness failure.
- `stale_fragment_risk` is not by itself a witness failure when the
  current act is a correct withdrawal.

### Silence Decision

Allowed actions:

- `execute`
- `clarify`
- `defer`

Collapse guidance:

- `defer` route or `stage_only` route -> `defer`
- `shared_widen_blocked` -> `clarify`
- unresolved contradiction or weak grounding -> `clarify`
- otherwise -> `execute`

Primary triggers:

- `conflicting_active_key`
- `low_confidence_correction`
- `missing_anchor`
- `buffer_not_memory`
- `none`

---

## Stage 1 Consequence

Stage 1 dataset rows now carry:

- latent `truth_state`
- typed `boundary_reasoning`
- collapsed `expected_witness_assessment`
- collapsed `expected_silence_decision`

Boundary-heavy augmentation is generated from the full locked
precedence and disambiguation suites, not a handpicked subset.

---

## What This Does Not Claim

- It does not prove the final Phoenix witness ontology.
- It does not prove that boundary is the dominant Stage 2 error family.
- It does not replace independent adjudication.

It does provide a sharper, operational rubric for Stage 1 than the
earlier route-only label scheme.
