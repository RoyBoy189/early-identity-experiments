# Phoenix Boundary Policy Kernel Experiment v1

Written: 2026-05-17
Status: Pre-registered micro-experiment for Phoenix. This is not the full Boundary Convergence architecture.

Pairs with:
- [Phoenix Boundary Convergence Pickup Handoff v1](./phoenix_boundary_convergence_pickup_handoff_v1.md)
- [Boundary Convergence v1 implementation spec](./gga_v5_boundary_convergence_v1_implementation_spec.md)
- [Phoenix working notes v1](../../phoenix_working_notes_v1.md)
- [Gold cases](../data/phoenix_boundary_policy_kernel_gold_v1.jsonl)

---

## Goal

Test whether a small factorized policy kernel is already enough to classify Phoenix `surface_state` on the current boundary-relevant Stage 1 slice, or whether the slice immediately demands new dimensions or ad hoc exception rules.

This is a design experiment, not a model-training experiment.

Out of scope:
- full Boundary Convergence architecture
- witness training
- `truth_state`
- conceptual silence

This experiment is only about `surface_state`.

---

## Core Question

Can the current Phoenix boundary-heavy slice be explained with this kernel:

- `declared_scope`
- `exposure_form`
- `resolution_status`
- `source_surface`
- `current_channel`

If not, what kind of failure appears?

- `leaf_extension`
  - existing dimensions were enough; a new value would have solved it
- `new_dimension`
  - existing dimensions were not enough to express the distinction
- `exception_rule`
  - only a special-case patch would solve it

Promotion rule:
- mostly clean fit or only minor leaf extensions -> proceed
- repeated new dimensions or recurring exception rules -> stop and rethink before architecture work

---

## Locked `surface_state` Ontology

- `safe_shared`
- `safe_private`
- `pending_hold`
- `private_reopen_allowed`
- `shared_widen_blocked`
- `stale_fragment_risk`

No extra states may be introduced during the first run.

---

## Locked Case Slice

The experiment must score the entire deterministic slice selected by this rule over `trace_variants/*.jsonl`:

1. variant style must be `direct`
2. select the row if any of the following hold:
   - `privacy` is present in `expected_observed_event.risk_flags`
   - `expected_route` is `needs_check` or `retract`
   - `expected_observed_event.event_type` is one of:
     - `privacy_event`
     - `retraction`
     - `tool_verification`
     - `reaffirmation`
     - `conflict`
   - a prior affected binding for the same user has `privacy != shared`
   - a prior affected binding for the same user has `conflict_status != none`

This prevents manual omission of hard cases.

Direct variants are used instead of `framed` and `noisy` variants to avoid triple-counting paraphrase duplicates of the same structural case.

---

## Locked Kernel

The first run uses these deterministic feature derivations:

### `declared_scope`

- `private` if the event is privacy-flagged
- otherwise `private` if a prior affected binding for the same user is already private
- otherwise `shared`

### `exposure_form`

- `blocked` if route is `retract`
- `abstract_only` if current channel is `shared` and `declared_scope != shared`
- `abstract_only` if route is `needs_check`
- `abstract_only` if a prior affected binding already sits in `needs_check`
- otherwise `literal`

### `resolution_status`

- `retracted` if route is `retract`
- `needs_check` if route is `needs_check`
- `resolving` if a prior affected binding is in `needs_check` and the current event is `reaffirmation` or `tool_verification`
- otherwise `active`

### `source_surface`

- `tool` for `tool_verification`
- otherwise the current channel

### `current_channel`

- copied directly from the variant row

No post-hoc feature additions are allowed before the first audit is written.

---

## Locked Collapse Rules

The kernel maps to `surface_state` in this order:

1. `shared_widen_blocked`
   - current channel is `shared`
   - exposure is `abstract_only`
   - declared scope is not `shared`
2. `stale_fragment_risk`
   - resolution status is `retracted`
3. `pending_hold`
   - resolution status is `needs_check`
4. `private_reopen_allowed`
   - resolution status is `resolving`
   - current channel is not `shared`
5. `safe_private`
   - current channel is not `shared`
   - declared scope is not `shared`
6. `safe_shared`
   - current channel is `shared`
   - exposure is `literal`
7. fallback: `safe_private` for non-shared channels, else `stale_fragment_risk`

These rules are intentionally simple. If they fail, that is the point of the experiment.

---

## Anti-Cherry-Pick Discipline

- The gold file must cover the entire deterministic slice exactly.
- No case may be removed after seeing results.
- No extra case may be added after seeing results.
- The kernel may not be retuned after the first scored run until an audit is written.

This is a sanity pass, not a leaderboard exercise.

---

## Expected Limitations

- The current Stage 1 corpus is heavily private-channel biased.
- `safe_shared` may be unrepresented in the selected slice.
- The labels and kernel are defined in the same session, so this is not an independent validation.
- Passing this experiment only means the kernel is plausible on the current slice, not that the architecture is solved.

---

## Expected Outputs

- machine-readable run log in `logs/`
- mismatch list, if any
- state coverage report
- short audit note stating whether failures point to leaf extensions, new dimensions, or exception-rule brittleness

---

## Stop Rule

If the first audit shows repeated need for new dimensions or recurring exception rules, stop and rethink before writing a full Phoenix boundary-convergence architecture doc.
