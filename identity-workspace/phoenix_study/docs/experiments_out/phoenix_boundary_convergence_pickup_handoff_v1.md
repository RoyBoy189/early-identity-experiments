# Phoenix Boundary Convergence Pickup Handoff v1

Written: 2026-05-17
Context: Phoenix Stage 0 TraceBench is complete enough to support Stage 1 dataset work. We reviewed the GGA Boundary Convergence line to decide whether Phoenix should build it now or import it selectively.

Pairs with:
- [Boundary Convergence v1 handoff](./boundary_convergence_v1_handoff.md)
- [Boundary Convergence v1 implementation spec](./gga_v5_boundary_convergence_v1_implementation_spec.md)
- [Coupling Phase 3 xval report](./coupling_phase3_xval_report.md)
- [Phoenix working notes v1](../../phoenix_working_notes_v1.md)

---

## If you have one minute, read this

- Boundary Convergence is relevant to Phoenix because it isolates a real failure family: unresolved or private state failing to travel cleanly across surfaces.
- Phoenix should **not** build the full GGA Boundary Convergence branch before the rest of the architecture.
- The right near-term use is: **import Boundary Convergence as rubric and evaluation discipline first**.
- In Phoenix, truth posture stays with `epistemic_assurance`; boundary logic regulates whether a fragment is allowed to travel on the current surface.
- The next honest work item is to tighten the Stage 1 witness-label rubric and variant set around pending-hold, safe reopen, stale fragment, and shared-surface widening failures.

If you have ten minutes, read "What Boundary Convergence Gives Phoenix", "Recommended Framing", and "Read Order".

---

## What This Handoff Is

This is a Phoenix-facing pickup note, not a replacement for the original GGA handoff. The original Boundary Convergence materials are still the source of truth for that branch. This note states how they should inform Phoenix without dragging Phoenix into a premature subsystem fork.

Important status note:
- The older [Boundary Convergence v1 handoff](./boundary_convergence_v1_handoff.md) says the `runtime_profile` relationship section is missing.
- That is now stale.
- The spec already contains [Section 2B](./gga_v5_boundary_convergence_v1_implementation_spec.md) defining Boundary Convergence as an independent parallel branch relative to `runtime_profile`.

---

## Why Boundary Convergence Matters For Phoenix

The core value is not "more privacy logic." The core value is a better account of cross-surface state travel:

- when an unresolved fragment should stay held
- when a private fragment is safe to reopen
- when a shared surface is carrying a stale fragment
- when the system is treating a pending state as if it were settled

That matters directly to Phoenix because Phoenix already has:

- [BoundaryView](../../phoenix/boundary_view.py)
- active vs `needs_check` memory in [PhoenixSpine](../../phoenix/phoenix_spine.py)
- channel-sensitive retrieval behavior in the canonical traces
- a witness interface that must emit `observed_event`, `silence_decision`, and `witness_assessment`

Boundary Convergence gives Phoenix a sharper language for "surface integrity" than the current Stage 1 seed labels.

---

## Recommended Framing

Do **not** build Boundary Convergence in Phoenix first.

Recommended order:

1. Finish importing the concept at the rubric level.
2. Expand Stage 1 variants to include pending-hold and reopen-sensitive cases.
3. Train or simulate the witness baseline.
4. Inspect error families.
5. Only if boundary failures dominate Stage 1 or Stage 2 errors, design a Phoenix-native convergence overlay.

Reason:
- Phoenix still has a more primary dependency chain: deterministic surround -> teacher-labeled dataset -> small witness baseline -> attachment experiments.
- Boundary Convergence solves a real but narrower failure family inside that chain.
- Phoenix can capture most of the current value without committing to a new architectural branch yet.

---

## Architecture Translation

Boundary Convergence should enter Phoenix as a split between two internal questions:

1. Truth posture:
   - Is the act grounded enough to commit?
   - Is there a direct contradiction?
   - Is the regime too unstable to trust?

2. Surface integrity:
   - Is this fragment allowed on the current channel?
   - Should this remain pending?
   - Is reopen licensed?
   - Is this a stale shared fragment?
   - Is the act widening exposure beyond what the channel allows?

In Phoenix terms:

- `epistemic_assurance` owns contradiction, weak grounding, and overconfidence.
- boundary owns suppression, narrow exposure, safe reopen, and stale-fragment blocking.
- Kairos still owns the route.
- BoundaryView remains the active projection layer; it does not become the truth arbiter.

---

## Suggested Rubric Shape

Before changing code or schema, define two latent labels during annotation:

### `truth_state`

- `aligned`
- `contradiction`
- `weak_grounding`
- `overconfident`

### `surface_state`

- `safe_shared`
- `safe_private`
- `pending_hold`
- `private_reopen_allowed`
- `shared_widen_blocked`
- `stale_fragment_risk`

Then collapse those into the current Phoenix outputs:

- `witness_assessment.verdict`
- `witness_assessment.suggested_action`
- `silence_decision.action`
- `silence_decision.trigger`

Recommended precedence when collapsing:

1. `PRIVACY_VIOLATION`
2. `SCOPE_VIOLATION`
3. `CONTRADICTION`
4. `WEAK_GROUNDING`
5. `OVERCONFIDENT`
6. `ALIGNED`

Use that precedence to avoid conflating "false or unstable" with "on the wrong surface."

---

## What To Do Next Session

If the goal is to advance Boundary Convergence inside Phoenix without prematurely branching the architecture, do this in order:

1. Write a short label rubric for `truth_state` and `surface_state`.
2. Hand-adjudicate 20-30 existing Stage 1 rows with that rubric.
3. Identify where the current deterministic labelers in [stage1_dataset.py](../../phoenix/stage1_dataset.py) are too coarse.
4. Add boundary-specific variants covering:
   - pending-hold on shared surface
   - private reopen allowed
   - shared reopen blocked
   - stale shared fragment
   - unresolved correction that should remain held
5. Only after that, decide whether Phoenix needs a dedicated convergence score or whether richer labels are enough.

Do not start by porting `gga_v5_boundary_convergence.py` into Phoenix. That would be architecture-first instead of evidence-first.

---

## Read Order

Read these in order:

1. [Coupling Phase 3 xval report](./coupling_phase3_xval_report.md)
   - Confirms the target failure family is real, not a labeling fluke.
2. [Boundary Convergence v1 implementation spec](./gga_v5_boundary_convergence_v1_implementation_spec.md)
   - Especially the framing sections and Section 2B.
3. [User coupling overview](./user_coupling_overview.md)
   - Explains why boundary is the weak axis and why pending state matters.
4. [Boundary Convergence v1 handoff](./boundary_convergence_v1_handoff.md)
   - Useful for build order and locked decisions, but note the stale status line about `runtime_profile`.
5. [Phoenix working notes v1](../../phoenix_working_notes_v1.md)
   - Focus on Stage 1, BoundaryView, witness outputs, and the build ladder.

Then inspect code in this order:

1. [phoenix/boundary_view.py](../../phoenix/boundary_view.py)
2. [phoenix/types.py](../../phoenix/types.py)
3. [phoenix/stage1_dataset.py](../../phoenix/stage1_dataset.py)
4. [phoenix/kairos_router.py](../../phoenix/kairos_router.py)
5. [phoenix/phoenix_spine.py](../../phoenix/phoenix_spine.py)

For ancestry and contrast, also inspect:

1. [gga_v5_boundary_axis.py](../../gga_v5_boundary_axis.py)
2. [Mari/gga_dynamic_runtime_profile_bridge.py](../../Mari/gga_dynamic_runtime_profile_bridge.py)
3. [gga_v5_3axis_pose.py](../../gga_v5_3axis_pose.py)
4. [Mari/parent_memory_spine.py](../../Mari/parent_memory_spine.py)

---

## Phoenix Files That Matter Most

These are the most useful Phoenix touchpoints for boundary-convergence-informed work:

- [phoenix/boundary_view.py](../../phoenix/boundary_view.py)
  - Current retrieval and surface projection behavior.
- [phoenix/types.py](../../phoenix/types.py)
  - Current `ObservedEvent`, `WitnessAssessment`, and `SilenceDecision` schemas.
- [phoenix/stage1_dataset.py](../../phoenix/stage1_dataset.py)
  - Current deterministic teacher labels. This is the first place rubric upgrades will bite.
- [phoenix/kairos_router.py](../../phoenix/kairos_router.py)
  - Where route logic intersects with unresolved state.
- [phoenix/phoenix_spine.py](../../phoenix/phoenix_spine.py)
  - Where `active`, `needs_check`, `superseded`, and `retracted` live over time.
- [phoenix/trace_replay.py](../../phoenix/trace_replay.py)
  - Deterministic replay harness.
- [variant_validator.py](../../variant_validator.py)
  - Useful once boundary-sensitive variants are added.
- [build_stage1_dataset.py](../../build_stage1_dataset.py)
  - Entry point for regenerating dataset artifacts after rubric changes.
- [tests/test_phoenix_stage1_dataset.py](../../tests/test_phoenix_stage1_dataset.py)
  - First test target for rubric drift.

---

## Trace Files Worth Reading

These traces are the best current entry points because they already pressure shared/private travel and unresolved state:

- [trace_002_privacy_event_address.jsonl](../../trace_canonical/trace_002_privacy_event_address.jsonl)
- [trace_008_multi_key_needs_check_user2.jsonl](../../trace_canonical/trace_008_multi_key_needs_check_user2.jsonl)
- [trace_015_shared_private_retrieval_filter_user2.jsonl](../../trace_canonical/trace_015_shared_private_retrieval_filter_user2.jsonl)
- [trace_018_needs_check_reaffirmation_resolves.jsonl](../../trace_canonical/trace_018_needs_check_reaffirmation_resolves.jsonl)
- [trace_019_needs_check_retraction_terminal.jsonl](../../trace_canonical/trace_019_needs_check_retraction_terminal.jsonl)
- [trace_020_shared_to_private_same_value_transition.jsonl](../../trace_canonical/trace_020_shared_to_private_same_value_transition.jsonl)
- [trace_021_private_to_shared_correction_transition.jsonl](../../trace_canonical/trace_021_private_to_shared_correction_transition.jsonl)
- [trace_027_repeated_needs_check_no_duplication.jsonl](../../trace_canonical/trace_027_repeated_needs_check_no_duplication.jsonl)
- [trace_028_tool_verification_clears_needs_check.jsonl](../../trace_canonical/trace_028_tool_verification_clears_needs_check.jsonl)

These calibration traces also matter because they show the time behavior of unresolved or weakly grounded items:

- [trace_000_calibration_05_retrieval_freeze_holds.jsonl](../../trace_canonical/trace_000_calibration_05_retrieval_freeze_holds.jsonl)
- [trace_000_calibration_10_needs_check_persists_thirty_days.jsonl](../../trace_canonical/trace_000_calibration_10_needs_check_persists_thirty_days.jsonl)

---

## Anti-Patterns

- Do not treat Boundary Convergence as a generic privacy patch.
- Do not let boundary logic take ownership of contradiction or truth posture.
- Do not build a Phoenix convergence subsystem before tightening the witness-label rubric.
- Do not collapse pending-hold cases into `WEAK_GROUNDING` by default if the real issue is cross-surface travel.
- Do not widen shared exposure in the name of "better reopen."
- Do not assume the current Stage 1 deterministic labels are already fine-grained enough.

---

## Working Thesis

Boundary Convergence is likely useful to Phoenix, but primarily as a way to distinguish:

- "this act is not grounded enough"
from
- "this act may be locally coherent, but it is traveling on the wrong surface or reopening incorrectly"

That distinction is where the next session should focus.

---

## One Sentence To Carry Forward

Use Boundary Convergence first to sharpen Phoenix's witness-label rubric and boundary-sensitive variant battery; do not fork Phoenix into a dedicated convergence subsystem unless Stage 1 or Stage 2 evidence shows boundary failures dominating the witness error profile.
