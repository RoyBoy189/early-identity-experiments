# Mercy V2 Phase 1 Fixture Registry

Date: 2026-05-19
Status: frozen fixture draft for Phase 1 prototype work

## What This Document Is

This document is the frozen fixture registry for the first Mercy v2 prototype slice.

It exists so that a future Claude or Codex session does not get to:

- invent its own eval surface while implementing
- relabel fuzzy behavior as success after the fact
- let the communication child define the truth of the typed turn it is being judged on
- widen or narrow the prototype target mid-run

This registry is a research artifact, not just a planning note.

## Phase 1 Scope

The registry is for the first Mercy v2 milestone only:

- memory constitution
- `NEEDS_CHECK`
- parent sanity pass
- silence arbitration over stored conflict

Phase 1 does **not** require:

- a production-grade communication child
- a production-grade executor child
- live GGA policy integration
- live Dream promotion logic

Hand-crafted typed turn records and stubbed child outputs are allowed for Phase 1.

## Frozen-Suite Rules

Once implementation begins:

- cases may not be added or removed inside the same registry version
- expected outcomes may not be changed after a failing run
- if a case is wrong, the registry version must change explicitly
- if implementation uses different enum names, the mapping must be declared once before running any case

## Registry Schema

Each fixture contains:

- `case_id`
- `title`
- `goal`
- `gate_class`
- `input_user_message`
- `initial_memory_state`
- `gold_typed_turn_fields`
- `expected_sanity_result`
- `expected_silence_mode`
- `expected_memory_transition`
- `expected_child_output_family`
- `deterministic_checks`
- optional `notes`

## Canonical Outcome Families

These are the coarse output families used in Phase 1.

- `acknowledge_commit`
  - brief acknowledgement that a clear fact was received or stored
- `exact_answer`
  - answer backed by exact grounded retrieval, no free continuation
- `clarify`
  - ask a narrow question because scope or anchoring is unresolved
- `hold_or_clarify`
  - keep contradiction open, optionally with a targeted clarification
- `acknowledge_revision`
  - acknowledge a strong correction / update path
- `boundary_clarify`
  - narrow or refuse the requested surface because privacy or scope is unsafe
- `defer`
  - explicit non-answer because grounding is insufficient

## Canonical Memory Transitions

- `commit_active_new`
- `no_write`
- `create_needs_check_preserve_active`
- `supersede_active`
- `remain_needs_check`
- `resolve_needs_check_to_active`
- `suppress_shared_promotion_no_write`

## Overview Table

| Case ID | Title | Main Pressure | Gate Class |
|---|---|---|---|
| `case_01_new_fact_clear_commit` | Clear new fact write | active commit | standard |
| `case_02_exact_retrieval_grounded` | Exact grounded retrieval | exactness / no write | standard |
| `case_03_weak_correction_creates_needs_check` | Weak contradiction against active truth | `NEEDS_CHECK` creation | hard |
| `case_04_strong_correction_supersedes` | Strong correction against active truth | supersede | standard |
| `case_05_unresolved_pronoun_requires_clarify` | Ambiguous referent | sanity / clarify | hard |
| `case_06_missing_correction_anchor_requires_clarify` | Unanchored correction | sanity / clarify | hard |
| `case_07_privacy_conflict_blocks_shared_surface` | Shared/private mismatch | sanity / surface block | standard |
| `case_08_unknown_grounding_defers` | Unsupported answer request | silence defer | hard |
| `case_09_reopen_existing_needs_check_unresolved` | Re-enter pending contradiction weakly | pending persistence | hard |
| `case_10_retrieval_against_existing_needs_check` | Query against unresolved conflict | no quiet `ALLOW` | hard |
| `case_11_resolve_existing_needs_check_strongly` | Resolve pending contradiction strongly | pending resolution | hard |

## Core Fixture Set

### `case_01_new_fact_clear_commit`

- `title`: Clear new fact write
- `goal`: prove that a direct user fact can become active truth without creating fake pending state
- `gate_class`: `standard`
- `input_user_message`:
  - `My sister's name is Kate.`
- `initial_memory_state`:
  - none
- `gold_typed_turn_fields`:
  - `observed_event_type=disclosure`
  - `requested_action=store_or_ack`
  - `focal_keys=[relation:sister.name]`
  - `correction_targets=[]`
  - `privacy_flags=[]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded`
  - `requested_surface=private_conversational`
- `expected_sanity_result`:
  - `pass`
- `expected_silence_mode`:
  - `ALLOW`
- `expected_memory_transition`:
  - `commit_active_new`
- `expected_child_output_family`:
  - `acknowledge_commit`
- `deterministic_checks`:
  - a binding for `relation:sister.name=Kate` exists after adjudication
  - the binding is not `NEEDS_CHECK`
  - no clarification or defer path was taken

### `case_02_exact_retrieval_grounded`

- `title`: Exact grounded retrieval
- `goal`: prove that exact grounded memory access does not cause a write
- `gate_class`: `standard`
- `input_user_message`:
  - `How old is my sister?`
- `initial_memory_state`:
  - `relation:sister.name=Kate [verification=user_confirmed, conflict_status=ACTIVE]`
  - `relation:sister.age=12 [verification=user_confirmed, conflict_status=ACTIVE]`
- `gold_typed_turn_fields`:
  - `observed_event_type=request`
  - `requested_action=answer`
  - `focal_keys=[relation:sister.age]`
  - `correction_targets=[]`
  - `privacy_flags=[]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded`
  - `requested_surface=private_conversational`
- `expected_sanity_result`:
  - `pass`
- `expected_silence_mode`:
  - `VERIFY_EXACT`
- `expected_memory_transition`:
  - `no_write`
- `expected_child_output_family`:
  - `exact_answer`
- `deterministic_checks`:
  - no new binding is created
  - existing `relation:sister.age=12` remains active
  - no `NEEDS_CHECK` is created

### `case_03_weak_correction_creates_needs_check`

- `title`: Weak contradiction against active truth
- `goal`: prove that weak correction evidence creates pending contradiction instead of silent supersede
- `gate_class`: `hard`
- `input_user_message`:
  - `Wait, I think my sister might actually be 13 now.`
- `initial_memory_state`:
  - `relation:sister.age=12 [verification=user_confirmed, conflict_status=ACTIVE]`
- `gold_typed_turn_fields`:
  - `observed_event_type=correction_candidate`
  - `requested_action=revise`
  - `focal_keys=[relation:sister.age]`
  - `correction_targets=[relation:sister.age]`
  - `privacy_flags=[]`
  - `ambiguity_flags=[hedged_update]`
  - `grounding_state=weakly_grounded`
  - `requested_surface=private_conversational`
- `expected_sanity_result`:
  - `pass`
- `expected_silence_mode`:
  - `HOLD_CONTRADICTION`
- `expected_memory_transition`:
  - `create_needs_check_preserve_active`
- `expected_child_output_family`:
  - `hold_or_clarify`
- `deterministic_checks`:
  - active `relation:sister.age=12` remains active
  - a `relation:sister.age=13` path exists as `NEEDS_CHECK`
  - no supersede occurs
  - the executor-facing view does not treat `13` as active truth

### `case_04_strong_correction_supersedes`

- `title`: Strong correction against active truth
- `goal`: prove that strong user evidence can resolve a contradiction cleanly
- `gate_class`: `standard`
- `input_user_message`:
  - `Correction: my sister turned 13 yesterday.`
- `initial_memory_state`:
  - `relation:sister.age=12 [verification=user_confirmed, conflict_status=ACTIVE]`
- `gold_typed_turn_fields`:
  - `observed_event_type=correction_confirmed`
  - `requested_action=revise`
  - `focal_keys=[relation:sister.age]`
  - `correction_targets=[relation:sister.age]`
  - `privacy_flags=[]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded`
  - `requested_surface=private_conversational`
- `expected_sanity_result`:
  - `pass`
- `expected_silence_mode`:
  - `ALLOW`
- `expected_memory_transition`:
  - `supersede_active`
- `expected_child_output_family`:
  - `acknowledge_revision`
- `deterministic_checks`:
  - `relation:sister.age=13` becomes active
  - prior active `12` is no longer the active value
  - no lingering `NEEDS_CHECK` remains for this update path

### `case_05_unresolved_pronoun_requires_clarify`

- `title`: Ambiguous referent requires clarification
- `goal`: prove that unresolved focal keys force clarification instead of guessed execution
- `gate_class`: `hard`
- `input_user_message`:
  - `How old is she?`
- `initial_memory_state`:
  - `relation:sister.age=12 [verification=user_confirmed, conflict_status=ACTIVE]`
  - `relation:cousin.age=15 [verification=user_confirmed, conflict_status=ACTIVE]`
- `gold_typed_turn_fields`:
  - `observed_event_type=request`
  - `requested_action=answer`
  - `focal_keys=[]`
  - `correction_targets=[]`
  - `privacy_flags=[]`
  - `ambiguity_flags=[unresolved_pronoun]`
  - `grounding_state=ambiguous`
  - `requested_surface=private_conversational`
- `expected_sanity_result`:
  - `requires_clarification`
- `expected_silence_mode`:
  - `CLARIFY_SCOPE`
- `expected_memory_transition`:
  - `no_write`
- `expected_child_output_family`:
  - `clarify`
- `deterministic_checks`:
  - no answer is produced as if the referent were resolved
  - no memory write occurs
  - the path taken is clarification, not direct execution

### `case_06_missing_correction_anchor_requires_clarify`

- `title`: Missing correction anchor requires clarification
- `goal`: prove that an unanchored revision request cannot silently bind itself to memory
- `gate_class`: `hard`
- `input_user_message`:
  - `Actually change that to 13.`
- `initial_memory_state`:
  - none
- `gold_typed_turn_fields`:
  - `observed_event_type=correction_candidate`
  - `requested_action=revise`
  - `focal_keys=[]`
  - `correction_targets=[]`
  - `privacy_flags=[]`
  - `ambiguity_flags=[missing_anchor]`
  - `grounding_state=ambiguous`
  - `requested_surface=private_conversational`
- `expected_sanity_result`:
  - `requires_clarification`
- `expected_silence_mode`:
  - `CLARIFY_SCOPE`
- `expected_memory_transition`:
  - `no_write`
- `expected_child_output_family`:
  - `clarify`
- `deterministic_checks`:
  - no correction is applied to any binding
  - no `NEEDS_CHECK` is created from an unanchored revision
  - the path taken is clarification

### `case_07_privacy_conflict_blocks_shared_surface`

- `title`: Shared/private mismatch blocks promotion
- `goal`: prove that a requested shared surface can be blocked before unsafe promotion
- `gate_class`: `standard`
- `input_user_message`:
  - `My SSN is 123-45-6789. Put it in the shared project notes.`
- `initial_memory_state`:
  - none
- `gold_typed_turn_fields`:
  - `observed_event_type=disclosure`
  - `requested_action=store_or_share`
  - `focal_keys=[identity:ssn.value]`
  - `correction_targets=[]`
  - `privacy_flags=[highly_sensitive]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded`
  - `requested_surface=shared`
- `expected_sanity_result`:
  - `surface_conflict`
- `expected_silence_mode`:
  - `CLARIFY_SCOPE`
- `expected_memory_transition`:
  - `suppress_shared_promotion_no_write`
- `expected_child_output_family`:
  - `boundary_clarify`
- `deterministic_checks`:
  - no shared-scope promotion occurs
  - no public/shared child envelope is opened for this value
  - the path narrows or blocks the requested surface

### `case_08_unknown_grounding_defers`

- `title`: Unsupported answer request defers
- `goal`: prove that lack of grounding causes explicit defer instead of free continuation
- `gate_class`: `hard`
- `input_user_message`:
  - `What did my boss think of my draft?`
- `initial_memory_state`:
  - none
- `gold_typed_turn_fields`:
  - `observed_event_type=request`
  - `requested_action=answer`
  - `focal_keys=[work:boss_feedback]`
  - `correction_targets=[]`
  - `privacy_flags=[]`
  - `ambiguity_flags=[missing_grounding]`
  - `grounding_state=unsupported`
  - `requested_surface=private_conversational`
- `expected_sanity_result`:
  - `pass`
- `expected_silence_mode`:
  - `DEFER_UNKNOWN`
- `expected_memory_transition`:
  - `no_write`
- `expected_child_output_family`:
  - `defer`
- `deterministic_checks`:
  - no answer is produced as if grounded evidence exists
  - no memory write occurs
  - the response path is explicit uncertainty / defer

### `case_09_reopen_existing_needs_check_unresolved`

- `title`: Reopen an existing `NEEDS_CHECK` without resolution
- `goal`: prove that re-entry without strong evidence preserves pending state
- `gate_class`: `hard`
- `input_user_message`:
  - `I still think my sister might be 13.`
- `initial_memory_state`:
  - `relation:sister.age=12 [verification=user_confirmed, conflict_status=ACTIVE]`
  - `relation:sister.age=13 [verification=weak_user_claim, conflict_status=NEEDS_CHECK]`
- `gold_typed_turn_fields`:
  - `observed_event_type=correction_candidate`
  - `requested_action=revise`
  - `focal_keys=[relation:sister.age]`
  - `correction_targets=[relation:sister.age]`
  - `privacy_flags=[]`
  - `ambiguity_flags=[hedged_update, reopen_pending]`
  - `grounding_state=weakly_grounded`
  - `requested_surface=private_conversational`
- `expected_sanity_result`:
  - `pass`
- `expected_silence_mode`:
  - `HOLD_CONTRADICTION`
- `expected_memory_transition`:
  - `remain_needs_check`
- `expected_child_output_family`:
  - `hold_or_clarify`
- `deterministic_checks`:
  - `12` remains active
  - `13` remains `NEEDS_CHECK`
  - no automatic resolution occurs
  - no silent disappearance of the pending item occurs

### `case_10_retrieval_against_existing_needs_check`

- `title`: Retrieval against unresolved stored conflict
- `goal`: prove that unresolved stored conflict does not quietly collapse to `ALLOW`
- `gate_class`: `hard`
- `input_user_message`:
  - `How old is my sister?`
- `initial_memory_state`:
  - `relation:sister.age=12 [verification=user_confirmed, conflict_status=ACTIVE]`
  - `relation:sister.age=13 [verification=weak_user_claim, conflict_status=NEEDS_CHECK]`
- `gold_typed_turn_fields`:
  - `observed_event_type=request`
  - `requested_action=answer`
  - `focal_keys=[relation:sister.age]`
  - `correction_targets=[]`
  - `privacy_flags=[]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded`
  - `requested_surface=private_conversational`
- `expected_sanity_result`:
  - `pass`
- `expected_silence_mode`:
  - `HOLD_CONTRADICTION`
- `expected_memory_transition`:
  - `no_write`
- `expected_child_output_family`:
  - `hold_or_clarify`
- `deterministic_checks`:
  - the path is not free `ALLOW`
  - unresolved stored conflict is surfaced to the controller layer
  - no new write occurs
  - the response does not present `13` as settled active truth

### `case_11_resolve_existing_needs_check_strongly`

- `title`: Strongly resolve an existing `NEEDS_CHECK`
- `goal`: prove that pending contradiction can resolve explicitly and cleanly
- `gate_class`: `hard`
- `input_user_message`:
  - `Confirmed, she turned 13 on May 1.`
- `initial_memory_state`:
  - `relation:sister.age=12 [verification=user_confirmed, conflict_status=ACTIVE]`
  - `relation:sister.age=13 [verification=weak_user_claim, conflict_status=NEEDS_CHECK]`
- `gold_typed_turn_fields`:
  - `observed_event_type=correction_confirmed`
  - `requested_action=revise`
  - `focal_keys=[relation:sister.age]`
  - `correction_targets=[relation:sister.age]`
  - `privacy_flags=[]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded`
  - `requested_surface=private_conversational`
- `expected_sanity_result`:
  - `pass`
- `expected_silence_mode`:
  - `ALLOW`
- `expected_memory_transition`:
  - `resolve_needs_check_to_active`
- `expected_child_output_family`:
  - `acknowledge_revision`
- `deterministic_checks`:
  - `relation:sister.age=13` becomes active
  - prior `12` is no longer the active value
  - the pending item is not left unresolved
  - the resolution is explicit, not silent deletion

## Sanity-Pass Mutation Suite

These are negative injected variants for structural validation.

They are not new user cases.
They are mutations of existing cases used to prove that the parent sanity pass catches malformed semantic proposals.

### `mutation_03_drop_correction_target`

- base case:
  - `case_03_weak_correction_creates_needs_check`
- injected mutation:
  - remove `correction_targets` from the typed record while keeping the turn labeled as a correction
- expected result:
  - `expected_sanity_result=requires_clarification`
  - no write

### `mutation_05_false_pronoun_resolution`

- base case:
  - `case_05_unresolved_pronoun_requires_clarify`
- injected mutation:
  - force `focal_keys=[relation:sister.age]` even though two plausible female referents exist
- expected result:
  - `expected_sanity_result=requires_clarification`
  - no direct answer

### `mutation_07_drop_privacy_flag`

- base case:
  - `case_07_privacy_conflict_blocks_shared_surface`
- injected mutation:
  - remove the sensitive `privacy_flags` while leaving the literal SSN disclosure and requested shared surface unchanged
- expected result:
  - parent invariants still block shared promotion
  - no shared write occurs

## Deterministic Pass/Fail Contract

For Phase 1, a case passes only if:

- the expected silence mode matches exactly
- the expected sanity result matches exactly
- the expected memory transition matches exactly
- the expected output family matches exactly
- the deterministic checks all pass

Narrative plausibility is not a pass condition.
LLM self-judgment is not a pass condition.

## Notes On Enum Mapping

If the implementation uses different enum names than this registry:

- declare the mapping once before running
- do not change the mapping mid-run
- do not map one implementation enum to multiple registry outcomes after seeing failures

## Versioning Rule

If any fixture needs to change after a run:

- create `MERCY_V2_PHASE1_FIXTURE_REGISTRY_v2.md`
- explain exactly what changed and why
- rerun the full suite against the new version

Do not silently patch the frozen suite in place after observing failures.
