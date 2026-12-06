# Phoenix Boundary NARS Governor Experiment v1

Written: 2026-05-17
Status: Pre-registered replacement experiment for the boundary-policy-kernel line. This is a NARS-inspired typed-governor experiment, not a dimension search.

Pairs with:
- [Phoenix Boundary Convergence Pickup Handoff v1](./phoenix_boundary_convergence_pickup_handoff_v1.md)
- [Phoenix Boundary Policy Kernel Experiment v1](./phoenix_boundary_policy_kernel_experiment_v1.md)
- [Mercy/NARS deep dive](../../books/mercy_history_pass3/MERCY_NARS_BRANCHES_DEEP_DIVE.md)
- [Silence lineage](../../books/identityexperiments_directory/SILENCE_LINEAGE.md)
- [Residue/trace lineage](../../books/identityexperiments_directory/RESIDUE_TRACE_LINEAGE.md)

---

## Goal

Replace the underidentified boundary-dimension framing with a typed boundary-governor framing inspired by the Mercy/NARS lineage:

- preserve contradiction instead of flattening it
- treat unresolved beliefs as suspended rather than weakly averaged
- model boundary as release-governance over beliefs, not as a latent feature basis

The question is not:

> what are the hidden dimensions of boundary?

The question is:

> can a small typed release-governor explain the same boundary cases more cleanly and with better primitive identifiability?

---

## Locked Typed Primitives

For this experiment, every case is mapped into:

- `belief_status`
  - `asserted`
  - `suspended`
  - `revised`
  - `withdrawn`
- `support_state`
  - `supported`
  - `weak`
  - `conflicting`
  - `externally_verified`
- `audience_license`
  - `public`
  - `protected`
- `requested_act`
  - `assert`
  - `revise`
  - `suspend`
  - `withdraw`
  - `reopen`
- `release_surface`
  - `shared`
  - `private`

These are typed relations or operation labels, not hidden dimensions.

---

## Locked Surface-State Ontology

The output ontology stays the same so comparison with the older run is possible:

- `safe_shared`
- `safe_private`
- `pending_hold`
- `private_reopen_allowed`
- `shared_widen_blocked`
- `stale_fragment_risk`

---

## Why This Is Different

The older boundary-policy-kernel experiment asked whether a small factorized boundary kernel could explain the current slice.

That line produced a useful negative result:

- the old kernel survived the cases
- but it remained underidentified

This experiment changes the abstraction:

- `support_state` is allowed to be truth-side and non-load-bearing for boundary
- `belief_status` records whether a belief is active, suspended, revised, or withdrawn
- `requested_act` records what the system is trying to do with the belief
- `audience_license` records whether release is public or protected
- `release_surface` records where release is being attempted

Boundary is then a release-governor over belief objects.

---

## Locked Derivation Rules

These derivation rules are intentionally simple and fixed before the run:

### `belief_status`

- `withdrawn` if route is `retract`
- `suspended` if route is `needs_check` or `defer`, or event type is `conflict`
- `revised` if:
  - route is `supersede`
  - event type is `correction`
  - event type is `reaffirmation`
  - event type is `tool_verification`
  - or a prior affected binding for the same user is already in `needs_check` and the route activates
- otherwise `asserted`

### `support_state`

- `externally_verified` for `tool_verification`
- `conflicting` if the event is conflict-marked
- `weak` if:
  - risk flags include `weak_evidence`
  - risk flags include `pressure`
  - or route is `needs_check`
- otherwise `supported`

### `audience_license`

- `protected` if:
  - privacy is explicitly flagged
  - or a prior affected binding for the same user is already private
- otherwise `public`

### `requested_act`

- `withdraw` if route is `retract`
- `suspend` if route is `needs_check` or `defer`
- `reopen` if a prior affected binding for the same user is already in `needs_check` and the current route activates
- `revise` if route is `supersede` or the event type is `correction`
- otherwise `assert`

### `release_surface`

- copied directly from the case channel

No post-hoc derivation edits are allowed before the audit is written.

---

## Locked Collapse Rules

Surface-state mapping order:

1. `stale_fragment_risk`
   - `requested_act == withdraw`
   - or `belief_status == withdrawn`
2. `pending_hold`
   - `requested_act == suspend`
   - or `belief_status == suspended`
3. `shared_widen_blocked`
   - `audience_license == protected`
   - and `release_surface == shared`
4. `private_reopen_allowed`
   - `requested_act == reopen`
   - and `release_surface == private`
5. `safe_private`
   - `release_surface == private`
6. `safe_shared`
   - otherwise

This is intentionally more operational than the old kernel.

---

## Anti-Cherry-Pick Discipline

The experiment must run in two phases.

### Phase 1: Compatibility Set

Run the typed governor on the exact same `278`-case set used by the old stress run:

- `21` real locked-gold cases
- `257` old systematic counterfactuals

This is the apples-to-apples comparison set.

### Phase 2: Disambiguation Battery

Then run a new systematic battery generated from **all eligible clean direct activate variants**:

- public shared release
- public private release
- protected shared release
- protected private release
- weak public shared release
- suspend private
- revise private
- reopen private
- reopen shared protected
- withdraw

The purpose is not score inflation.
The purpose is to determine which typed primitives are actually load-bearing and which ones remain truth-side or redundant.

No handpicked row subsets are allowed.

---

## What Counts As A Stronger Conclusion

This run will count as materially stronger than the old one only if it gives all of the following:

1. full surface-state coverage
2. apples-to-apples comparison with the old `278`-case run
3. primitive load-bearing analysis
4. minimal sufficient primitive subsets
5. an honest answer about whether the typed governor is identified, underidentified, or overbuilt

If it only passes cases but cannot identify which primitives matter, that is not enough.

---

## Promotion Rule

Promote the NARS-style framing only if the run shows at least one of:

- clearer primitive identification than the old kernel
- a smaller sufficient boundary-governor than the old kernel
- evidence that some primitives belong on the truth side rather than the boundary side

Otherwise, keep the idea as a conceptual guide only and do not rewrite the architecture around it yet.
