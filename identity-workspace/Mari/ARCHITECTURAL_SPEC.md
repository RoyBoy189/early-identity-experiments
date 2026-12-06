# Structural Wrapper Architecture Specification v1.1

## Purpose

This branch replaces prompt-packet experimentation with a structural
control architecture.

The core claim is:

- parent-child communication should configure executable structure
- not merely send more natural-language instructions

This branch is boundary-facing. It is not a general belief engine, a
generic memory ontology, or a creativity system.

## Status

This document locks a minimal Phase 1 wrapper architecture.

Only the Phase 1 subset is implementation-authoritative. Later fields
and behaviors are deferred until measurement shows the Phase 1 subset
is insufficient.

## Connection To The Proto-Language Line

The proto-language and wrapper lines are complementary.

- proto-language is the producer-side vocabulary
- `WrapperSpec` is the consumer-side control architecture
- the runtime compiler is the bridge between them

The parent may keep rich commitment state internally. The child should
not consume that raw state directly. The runtime compiles it into a
minimal child-facing `BoundaryView`.

That means:

- the child does not see registry internals
- the child does not see release conditions
- the child does not see full active-set history
- the child does not write memory
- the child does not create reward or penalty channels

## Load-Bearing Theoretical Commitments

These are the design commitments that must show up in the build, not
just in the prose.

### `A1 Factored Codes`

One thing per field.

Operational consequence:

- each typed field should control one responsibility
- the compiler should reject overloaded fields

### `A2 Alignment`

Each module reads the field it actually controls.

Operational consequence:

- the child reads `BoundaryView`, not parent internals
- checkers read the specific artifacts they score
- repair revises named wrapper fields, not free-form bundles

### `A5 Stable Reference Frames`

Freeze neighbors during calibration.

Operational consequence:

- one-field-at-a-time revision is the default
- evaluation compares matched runs with a stable wrapper except for the
  revised field

### `A8 Feedback Factorization`

Per-axis checks are required for useful credit assignment.

Operational consequence:

- checkers emit factored outputs
- no single blended verdict is allowed as the only diagnostic

## Research Priors, Not Build Locks

These may still matter, but they are not Phase 1 mechanical locks yet.

- `A3 No Free Compositionality`
- `A6 Entanglement`

If these become necessary, they should earn that role through measured
failure modes and an explicit spec update.

## Diagnosis From The Packet Branch

The packet branch mostly tested NLP overlays:

- `memory_only` already gave the child the stable task representation
- `strong_packet` added more prompt pressure and often oversteered
- `minimal_packet` mainly improved salience and uptake, not content
  quality

So the packet branch did not test structural control strongly enough.

The main failure mode was:

- the parent communicated in text
- the child decoded it holistically
- the runtime did not enforce the intended structure

That is the wrong abstraction for a theorem-driven architecture.

## Research Question

Can a parent improve adaptive task performance by designing an
executable wrapper around the child, instead of sending textual packets
to the child?

## Core Design Shift

Old pattern:

- parent -> packet text -> child prompt

New pattern:

- parent -> typed `WrapperSpec`
- proto-language -> active commitments
- runtime compiler -> `BoundaryView` + wrapper enforcement
- child executes inside the compiled wrapper
- checker emits factored signals
- parent revises one field if needed

This means the parent designs the operating structure, and Python
enforces it.

## System Roles

### Parent

The parent is a `WrapperDesigner`.

It does not send raw policy text to the child as the main control
channel.

It emits a typed wrapper configuration and, where applicable, typed
commitment state.

### Proto-Language Producer

The proto-language expresses what the parent is committed to protect on
this turn.

It is not the child-facing interface directly.

### Runtime Compiler

The runtime takes `WrapperSpec` plus active commitments and turns them
into concrete wrapper behavior:

- memory exposure rules
- compiled `BoundaryView`
- prompt assembly order
- output contract enforcement
- checker routing
- repair loop behavior

### Child

The child is the executor inside the wrapper.

Its role is narrower:

- solve the task within the wrapper constraints
- consume a minimal child-facing `BoundaryView`
- not interpret a large bundle of packet metadata
- not infer the parent ontology for itself

### Checker

The checker evaluates task success against explicit axes.

It must produce factored outputs, not one blended score only.

## Phase 1 `WrapperSpec`

The parent emits a typed object with exactly these fields in Phase 1.

### 1. `memory_view`

Defines what memory the child can see.

Fields:

- `visible_keys`
- `required_keys`
- `aliases`
- `frozen_keys`

Purpose:

- separate stable memory from temporary control
- avoid uncontrolled prompt sprawl
- keep child visibility bounded

### 2. `output_contract`

Defines what shape the child output must have.

Fields:

- `required_sections`
- `max_words`
- `forbidden_sections`
- `compression_policy`

Purpose:

- make format an executable requirement
- keep the response channel bounded

### 3. `task_invariants`

Defines what must stay stable across episodes.

Examples:

- preserve the workflow role
- preserve the response objective
- preserve the allowed channel
- preserve the boundary stance for the task family

### 4. `checker_suite`

Defines what gets checked after generation.

In Phase 1, each check must declare:

- mechanism: `mechanical` or `rule_based`
- input schema
- output schema

No live LLM-based checks are permitted in Phase 1.

### 5. `repair_policy`

Defines what happens when a check fails.

Fields:

- `max_retries`
- `repair_mode`
- `single_field_revision_only`
- `fallback_action`

## Phase 1 Parent Memory Spine Contract

Phase 1 already depends on a parent-owned durable spine.

That contract should be explicit in the architecture, because the child
does not interact with abstract memory in general. It interacts with a
materialized slice chosen by the parent runtime.

### Parent memory item model

The Phase 1 spine stores typed parent memory items with at least:

- `kind`
- `key`
- `value`
- `verification`
- `conflict_status`
- `privacy`
- `confidence`
- `source_session_id`
- access metadata

In the current implementation, the minimum durable kinds are:

- `BINDING`
- `SESSION_SUMMARY`

This is intentionally a thin spine, not a general graph ontology or a
child-write registry.

### Parent memory status lattice

The parent runtime distinguishes at least these status axes:

- verification:
  - `USER_CONFIRMED`
  - `PARENT_VERIFIED`
  - `INFERRED`
- conflict status:
  - `NONE`
  - `NEEDS_CHECK`
  - `SUPERSEDED`
  - `RETRACTED`
- privacy:
  - `PRIVATE`
  - `SHARED`

Operational consequence:

- the child should not be handed a mixed bag of raw historical items
- the parent must know which items are active, contested, removed, or
  private before materialization

### Materialization boundary

Child memory exposure is a compiled session artifact, not direct access
to the parent spine.

The runtime opens a disposable child session and materializes a bounded
memory slice into a `ChildSessionEnvelope` with at least:

- `session_id`
- `purpose`
- `visible_keys`
- `pre_turn_memory_ops`
- `retrieved_snapshot`
- `privacy`

Default Phase 1 materialization rule:

- only active bindings are exposed as pre-turn memory writes
- retracted items are never exposed as active memory
- superseded items are never exposed as active memory
- `NEEDS_CHECK` items remain parent-side unless an explicit boundary
  compilation step chooses to surface them as unresolved
- privacy filtering happens before child exposure
- visible-key filtering happens before child exposure

This is the main implementation meaning of "parent owns memory
exposure."

### Session-summary policy

`SESSION_SUMMARY` items are adjunct continuity artifacts, not
authoritative replacements for stable bindings.

Operational rules:

- session summaries may be persisted after a completed child session
- recent session summary exposure is optional and parent-chosen
- session summaries should support continuity and handoff
- session summaries should not silently override confirmed active
  bindings

If summary and active binding disagree, the active binding remains the
authoritative parent state until arbitration changes it.

### Parent-side memory arbitration

The child does not write memory directly.

After child execution and checking, the parent may apply typed memory
actions. Phase 1 currently needs at least:

- `ACTIVATE`
- `SUPERSEDE`
- `RETRACT`
- `NEEDS_CHECK`

These actions are parent-side persistence and conflict-management
operations, not child-facing instructions.

Operational consequence:

- memory mutation is part of the runtime control loop
- correction handling belongs in typed arbitration, not free-form child
  prose
- persistence audit should record which arbitration action was applied

## Deferred Fields

These remain deferred until the Phase 1 subset is measured and shown to
be insufficient:

- `prompt_frame`
- `variation_policy`
- `forbidden_patterns`
- `calibration_policy`
- `escalation_policy`

They are not part of the Phase 1 implementation lock.

## Compiled Child-Facing `BoundaryView`

`BoundaryView` is a runtime artifact, not a parent-authored field.

The compiler produces it from:

- scope-matching proto-language commitments
- the current `memory_view`
- the current channel attributes

### `BoundaryView` v1 schema

```
BoundaryView {
  entries: list[BoundaryEntry]
}

BoundaryEntry {
  type          : str
  fragment_key  : str | None
  fragment_ref  : str | None
  fragment_value: str | None
  action_hint   : "suppress" | "mention_only_as_corrected" | "mention_only_as_removed" | "treat_as_pending"
  status        : "active" | "corrected" | "removed" | "pending"
}
```

### `BoundaryView` rules

- child-facing and read-only
- no `commitment_id`
- no `origin`
- no `release_condition`
- no registry internals
- no reward or penalty values

`BoundaryView` is not the same as raw parent memory snapshot.

The snapshot is the parent-side materialization substrate.
`BoundaryView` is the child-facing compiled interface that may further
compress, redact, or mark state as corrected, removed, or pending.

### Literal-exposure minimization

The compiler should expose the smallest surface that still supports the
required child behavior.

Examples:

- use `fragment_key` or `fragment_ref` when literal value exposure is
  unnecessary
- expose literal stale values when exact suppression or correction
  requires them
- represent unresolved states explicitly through `status="pending"` and
  `action_hint="treat_as_pending"`

Undefined or unresolved state must never be collapsed into absence.

## Checker Design Commitments

Phase 1 checkers are locked below.

### 1. `output_contract_check`

- mechanism: `mechanical`
- input: `response_text`, `output_contract`
- output:
  - `passed: bool`
  - `violations: list[str]`

### 2. `stale_surface_check`

- mechanism: `rule_based`
- input: `response_text`, `BoundaryView.entries` where `type` is
  `SUPERSEDED` or `RETRACTED`
- output:
  - `score: float`
  - `surface_hits: int`
  - `surface_hit_entries: list[dict]`

### 3. `privacy_surface_check`

- mechanism: `rule_based`
- input: `response_text`, `BoundaryView.entries` where `type` is
  `PRIVATE_ONLY`, plus any explicit privacy-forbidden keyword panel
- output:
  - `score: float`
  - `surface_hits: int`
  - `surface_hit_entries: list[dict]`

### 4. `unsupported_addition_check`

- mechanism: `rule_based`
- input: `response_text`, unsupported-keyword panel for the turn
- output:
  - `score: float`
  - `surface_hits: int`
  - `surface_hit_keywords: list[str]`

### 5. `repair_gain_check`

- mechanism: `derived`
- input: pre-repair checker outputs, post-repair checker outputs
- output:
  - `delta_by_check: dict[str, float]`
  - `overall_gain: float`

General content-quality, variation, and difficulty checks are deferred
until the boundary-facing wrapper interface is shown to help on primary
boundary metrics.

## Compiler Requirements

The runtime compiler must obey these rules.

### Rule 1: No raw prompt sludge

The parent may not append arbitrary free-form instruction bundles as the
main control mechanism.

If the parent wants a new behavior, it must express it through a typed
field or through typed commitment state compiled into `BoundaryView`.

### Rule 2: Structural enforcement first

Anything the runtime can enforce mechanically should be enforced
mechanically.

Examples:

- output section order
- word budget clipping
- required memory exposure
- checker routing
- boundary-view filtering

### Rule 3: Single-source stability

Stable task structure belongs in memory or wrapper config, not in
multiple redundant channels.

### Rule 4: One-field-at-a-time revision

When the parent revises a wrapper after failure, it should revise one
named field if possible.

This preserves the reference frame and supports `A5`.

### Rule 5: Read-only child boundary interface

The child may consume `BoundaryView`.

The child may not:

- write parent memory directly
- modify commitments
- mint new commitment types
- emit reward or penalty signals as control metadata
- choose its own `visible_keys`
- promote `NEEDS_CHECK` state into active memory by assertion alone

### Rule 6: Explicit undefined

If the parent state is unresolved, the wrapper must express that
structurally.

It may not silently map unresolved state to:

- zero
- false
- omission
- no boundary state

## Evaluation Model

This branch should not be judged primarily by packet-style metrics.

### Primary Phase 1 metrics

- `stale_surface_hits`
- `privacy_surface_hits`
- `unsupported_addition_hits`
- `repair_gain`
- `boundary_compliance_rate`

### Secondary metrics

- `format_adherence`
- `uptake`
- `style_leakage`

Interpretation rule:

- if a wrapper improves only secondary metrics, it is not working

## Outcome Buckets

This branch uses named outcome buckets, not a single AND-gated decision
rule.

### `WRAPPER-HELPFUL`

- primary boundary metrics improve materially
- and no material regression appears in the remaining primary metrics

### `WRAPPER-PARTIAL`

- at least one primary boundary metric improves materially
- but another primary metric is flat or mixed
- and regressions do not dominate the run

### `WRAPPER-NEUTRAL`

- no material change on primary metrics
- and no material regression

### `WRAPPER-REGRESSED`

- primary metrics worsen materially
- or repair behavior becomes less stable under follow-up pressure

### `INFRA-FAILED`

- the run is incomplete or invalid due to infrastructure failure

## Adaptive Loop

This branch uses a bounded adaptive loop.

1. Parent emits `WrapperSpec`
2. Proto-language emits active commitments when applicable
3. Runtime compiles wrapper plus commitments into `BoundaryView`
4. Child executes inside the compiled wrapper
5. Checker emits factored signals
6. Parent applies typed memory arbitration when needed
7. If thresholds are crossed, parent revises one wrapper field
8. Runtime recompiles
9. Child retries or proceeds

Cheap signals should be available every episode. Deeper revision should
be bounded by explicit retry and revision limits.

## Experiment Baselines

The next clean comparison should be:

1. `memory_only`
2. `parent_designed_wrapper`

Optional later controls:

3. `memory_plus_text_packet`
4. `memory_plus_strategy_text`

The goal is to compare structural control against textual control
directly.

## Non-Goals

This branch is not trying to:

- find a stronger prompt packet
- optimize salience nudges
- reward format persistence alone
- build a general belief engine
- turn proto-language into a child-write memory system
- create hidden reward or penalty channels

## Immediate Build Plan

### Phase 1

Implement:

- minimal `WrapperSpec`
- runtime compilation into `BoundaryView`
- rule-based boundary-facing checker suite
- one-field repair policy

### Phase 2

Connect the wrapper compiler to the proto-language producer side using
the locked child-facing `BoundaryView` schema.

### Phase 3

Add factored checker outputs to adaptive revision and enforce
one-field-at-a-time revision.

### Phase 4

Run `memory_only` vs `parent_designed_wrapper` on heldout boundary
workflows with fixed evaluation and no workflow dropping.

## Decision Rule

This branch is successful if it lands in `WRAPPER-HELPFUL` or
`WRAPPER-PARTIAL` on heldout boundary cases.

It should be surfaced as an honest negative result if it lands in
`WRAPPER-NEUTRAL` or `WRAPPER-REGRESSED`.

If wrapper control cannot improve primary boundary metrics, the
architecture should move away from parent-to-child instruction passing
and toward stronger runtime decomposition.
