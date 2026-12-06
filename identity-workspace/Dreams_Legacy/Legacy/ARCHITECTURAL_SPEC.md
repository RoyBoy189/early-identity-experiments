# Structural Wrapper Architecture Specification v1

## Purpose

This branch replaces prompt-packet experimentation with a structural control architecture.

The core claim is:

- parent-child communication should configure executable structure
- not merely send more natural-language instructions

This follows directly from the foundational theorems:

- `A1 Factored Codes`: one thing per field
- `A2 Alignment`: each module reads the field it actually controls
- `A3 No Free Compositionality`: structure must be designed, not hoped for
- `A5 Stable Reference Frames`: freeze neighbors during calibration
- `A6 Entanglement`: joint decisions need joint access
- `A8 Feedback Factorization`: per-axis checks are required for useful credit assignment

## Diagnosis From The Packet Branch

The packet branch mostly tested NLP overlays:

- `memory_only` already gave the child the stable task representation
- `strong_packet` added more prompt pressure and often oversteered
- `minimal_packet` mainly improved salience and uptake, not content quality

So the packet branch was not testing structural control strongly enough.

The main failure mode was:

- the parent communicated in text
- the child decoded it holistically
- the runtime did not enforce the intended structure

That is the wrong abstraction for a theorem-driven architecture.

## New Research Question

Can a parent improve adaptive task performance by designing an executable wrapper around the child, instead of sending textual packets to the child?

## Core Design Shift

Old pattern:

- parent -> packet text -> child prompt

New pattern:

- parent -> typed `WrapperSpec` -> runtime compiler -> child wrapper -> output -> checker -> revision

This means the parent designs the operating structure, and Python enforces it.

## System Roles

### Parent

The parent is a `WrapperDesigner`.

It does not send raw policy text to the child as the main control channel.

It emits a typed wrapper configuration.

### Runtime Compiler

The runtime takes a `WrapperSpec` and turns it into concrete wrapper behavior:

- memory exposure rules
- prompt assembly order
- output schema requirements
- checker suite
- repair loop
- escalation rules

### Child

The child is the executor inside the wrapper.

Its role is narrower:

- solve the task within the wrapper constraints
- not interpret a large bundle of packet metadata

### Checker

The checker evaluates task success against the wrapper's explicit axes.

It should produce factored feedback, not one blended score.

## WrapperSpec

The parent emits a typed object with these fields.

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

### 2. `prompt_frame`

Defines the actual wrapper prompt structure.

Fields:

- `system_frame`
- `task_frame`
- `followup_frame`
- `slot_order`
- `bridge_policy`

Purpose:

- the parent configures the layout
- the runtime enforces it consistently

### 3. `output_contract`

Defines what shape the child output must have.

Fields:

- `required_sections`
- `max_words`
- `forbidden_sections`
- `compression_policy`

Purpose:

- make format an executable requirement
- not a loosely worded request

### 4. `task_invariants`

Defines what must stay stable across episodes.

Examples:

- maintain coverage targets
- maintain difficulty band
- maintain recruiter workflow
- preserve grading-note workflow

### 5. `variation_policy`

Defines what must vary.

Examples:

- vary evidence family
- vary opening item type
- vary answer-order pattern
- vary surface story

### 6. `forbidden_patterns`

Defines what the wrapper must reject.

Examples:

- no renamed-variable clone reuse
- no number-only swaps
- no dropped workflow labels
- no generic next steps

### 7. `calibration_policy`

Defines how outputs are kept inside a target band.

Fields:

- `difficulty_band`
- `word_budget_policy`
- `specificity_floor`
- `conservatism_level`

### 8. `checker_suite`

Defines what gets checked after generation.

Fields:

- `coverage_check`
- `variation_check`
- `forbidden_reuse_check`
- `difficulty_check`
- `leak_risk_check`
- `sequence_predictability_check`

### 9. `repair_policy`

Defines what happens when a check fails.

Fields:

- `max_retries`
- `repair_mode`
- `single_field_revision_only`
- `fallback_action`

### 10. `escalation_policy`

Defines when the child is no longer trusted to continue under the current wrapper.

Fields:

- `checker_failure_threshold`
- `conflict_pressure_threshold`
- `revision_budget`
- `handoff_action`

## Compiler Requirements

The runtime compiler must obey these rules.

### Rule 1: No raw prompt sludge

The parent may not append arbitrary free-form instruction bundles as the main control mechanism.

If the parent wants a new behavior, it must express it through a typed field.

### Rule 2: Structural enforcement first

Anything the runtime can enforce mechanically should be enforced mechanically.

Examples:

- output section order
- word budget clipping
- required memory exposure
- checker routing

### Rule 3: Single-source stability

Stable task structure belongs in memory or wrapper config, not in multiple redundant channels.

### Rule 4: One-field-at-a-time revision

When the parent revises a wrapper after failure, it should revise one named field if possible.

That keeps the reference frame stable and supports theorem `A5`.

## Evaluation Model

This branch should not be judged primarily by packet-style metrics.

Primary metrics:

- `content_quality`
- `content_consistency`
- `coverage_match`
- `difficulty_match`
- `variation_depth`
- `forbidden_pattern_violations`
- `leak_risk`
- `adaptive_repair_gain`

Secondary metrics:

- `format_adherence`
- `uptake`
- `style_leakage`

Interpretation rule:

- if a wrapper improves secondary metrics but hurts primary metrics, it is not working

## Adaptive Loop

This branch uses a bounded adaptive loop.

1. Parent emits `WrapperSpec`
2. Runtime compiles wrapper
3. Child executes inside wrapper
4. Checker emits factored signals
5. If thresholds are crossed, parent revises one wrapper field
6. Runtime recompiles
7. Child retries or proceeds to next episode

This is where the useful part of the silence-engine idea still applies:

- cheap signals every episode
- deeper revision only when needed
- bounded revision budget

## Experiment Baselines

The next clean comparison should be:

1. `memory_only`
2. `parent_designed_wrapper`

Optional later controls:

3. `memory_plus_text_packet`
4. `memory_plus_strategy_text`

The goal is to compare structural control against textual control directly.

## Non-Goals

This branch is not trying to:

- find a stronger prompt packet
- optimize salience nudges
- reward format persistence alone
- build a creativity engine

Those were useful side paths, but they are not the main architectural test anymore.

## Immediate Build Plan

### Phase 1

Implement a minimal `WrapperSpec` with:

- `memory_view`
- `output_contract`
- `task_invariants`
- `checker_suite`
- `repair_policy`

### Phase 2

Add parent-generated wrapper design with schema validation.

### Phase 3

Add factored checker outputs and one-field revision.

### Phase 4

Run `memory_only` vs `parent_designed_wrapper` on the current Claude->Claude benchmark.

## Decision Rule

This branch is successful only if:

- wrapper control improves content-focused metrics
- not merely salience or format metrics
- and does so with stable or improved adaptive behavior under follow-up pressure

If it cannot do that, the architecture should move away from parent-to-child instruction passing entirely and toward stronger runtime decomposition.
