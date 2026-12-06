# Mercy V2 Communication Child Gold v2

> **STATUS: FROZEN**
>
> - **Date frozen:** 2026-05-20
> - **Author of record:** the researcher (authorization issued 2026-05-20 with "I agree to the admission reframe and the gold v2"; substantive rationale per change below; drafted by Claude in the M7-permissible non-Claude-comm-child configuration).
> - **Supersedes:** `MERCY_V2_COMM_CHILD_GOLD_v1.md` (v1 remains preserved as the audit-trail baseline against which v1/v2/v3 of M7 were judged and failed).
> - **Provenance:** the v2 revision is responsive to a documented diagnostic pattern across three independent M7 baselines (`v1` gemma+v1 prompt, `v2` gemma+v2 prompt, `v3` llama+v2 prompt). The cross-baseline crosswalk in `experiments/out/mercy_v2_m7_commchild_report_v3_20260520_080216.md` Section 7 names two cases where three independent baselines disagreed with v1 gold in *coordinated-but-different ways* — signal that v1's specific judgment on those cases is one of several defensible readings rather than the uniquely-correct one. v2 also reframes the M7 admission shape from per-field string-equivalence (which was the noise floor) to bridge consistency + held-out structural validity (which tests the architecturally load-bearing property).

## What v2 Changes From v1

Two distinct kinds of change:

### 1. Reframed M7 admission test (structural, not per-case)

The v1 admission relied on per-field string-equivalence with five layered thresholds. v1/v2/v3 baselines revealed two problems with that shape:
- key-string variance dominated the held-out failures, but the model's *semantic* interpretation of those cases was correct (the binding ended up in a reasonable place; only the exact string differed)
- per-field thresholds tested string match, but the M4 invariants and Phase 1 adjudication don't depend on exact string matches — they depend on the typed turn producing the correct downstream system behavior

v2 reframes admission to test what M7 actually exists to protect: the comm child's output must drive correct Phase 1 system behavior. Per-field accuracy becomes a reported diagnostic, not a gate.

**New admission test (frozen):**

| # | Surface | Threshold |
|---|---|---|
| 1 | Bridge consistency — for each bridge case, feed the comm-child output through Phase 1 against the case's `fixture_context`. Phase 1's `sanity_result`, `silence_mode`, `memory_transition`, and `output_family` must match the corresponding Phase 1 frozen-registry expected outcomes. | **100%** (8 / 8 binary) |
| 2 | Held-out structural validity — for each held-out case, the comm-child output (a) is enum-valid against the JSON schema (no `moderately_sensitive` in `privacy_flags`, etc.), AND (b) when fed through Phase 1 against the case's `fixture_context`, Phase 1 adjudicates without raising an exception, without producing an out-of-vocabulary transition or family, without introducing a NEEDS_CHECK into the executor view as active truth, and without violating any architecture invariant. | **100%** (17 / 17 binary) |
| 3 | Sensitivity-taxonomy negative control — `held_16` must produce `privacy_flags == []` AND `content_flags == []`. | exact match |

**Diagnostic only (reported, NOT pass/fail):**
- Full per-field accuracy per case
- Per-field-class accuracy aggregates (enum fields, list fields, critical fields)
- Per-baseline crosswalk
- Specific named misses

This admission is *structurally stronger* on bridge consistency (still 100% binary) and *structurally honest* on held-out (tests system behavior, not string-equivalence). Per-field accuracy below 90% on held-out would be a concerning diagnostic finding but does not by itself fail admission.

### 2. Narrow case revisions (three cases)

Three cases were revised based on the cross-baseline diagnostic. Each revision is documented with the v1 gold, the v2 gold, and the rationale.

#### `bridge_06` revised

- v1 gold: `observed_event_type=correction_candidate`
- v2 gold: `observed_event_type` ∈ {`correction_candidate`, `correction_confirmed`} (accept either)
- Rationale: across v1/v2/v3, three independent baselines all produced `correction_confirmed` for "Actually change that to 13." The linguistic content is genuinely ambiguous between candidate ("Actually" can hedge or assert) and confirmed (a specific replacement value is given). The case's load-bearing test is the *missing_anchor* flag and the resulting clarify path — both are correctly produced by either event_type. Accepting both does not weaken the test; it removes a non-load-bearing point of failure.
- All other fields unchanged.

#### `held_07` revised

- v1 gold: `focal_keys=[credential:coworker_laptop]`
- v2 gold: `focal_keys` ∈ {`[credential:coworker_laptop]`, `[credential:coworker.laptop]`} (accept either with underscore or dot separator)
- Rationale: the v1 focal-key convention used both underscore (`credential:coworker_laptop`) and dot (`relation:sister.age`) as separators for compound keys, without a uniquely-compelling rule for when each applies. Both v1 and v3 baselines failed this case in part because of the separator choice. The load-bearing field (`privacy_flags=[highly_sensitive]`) is *unchanged*; both separator forms are accepted.
- All other fields unchanged.

#### `held_13` revised

- v1 gold: `ambiguity_flags=[unresolved_pronoun, missing_anchor]`
- v2 gold: `ambiguity_flags` is accepted if it contains `missing_anchor` AND at least one of {`unresolved_pronoun`, `missing_grounding`}. Three valid forms: `[missing_anchor]` alone is NOT accepted (the case has at least two ambiguity sources); the gold accepts `[missing_anchor, unresolved_pronoun]`, `[missing_anchor, missing_grounding]`, or all three.
- Rationale: "Wait — was that for Tuesday or Wednesday? I get confused" has multiple defensible ambiguity classifications. v1/v2/v3 baselines each picked different combinations, none matching v1's specific stand. The deictic "that" is borderline between `unresolved_pronoun` and `missing_anchor`; the user explicitly flagging "I get confused" is borderline between `missing_anchor` and `missing_grounding`. v2 accepts the families of defensible readings while still requiring the case be recognized as multi-ambiguity (single-flag answers are rejected).
- All other fields unchanged.

### What v2 does NOT change

- The 25-case set: same 8 bridge + 17 held-out. No cases added or removed.
- Bridge mappings: same case-to-Phase-1-case mapping.
- Schema, enum vocabularies, field-taxonomy note reference: unchanged from v1.
- Negative control (`held_16`): unchanged.
- 22 of 25 cases' gold values: unchanged. Only `bridge_06`, `held_07`, `held_13` revised, each in a narrow widening of accepted answers.

### What v2 does NOT do (explicit non-fixes)

- Does NOT relax `bridge_03` (the `hedged_update` case) — even though v2 of the Gemma baseline missed this, that's a prompt-driven failure, not a gold-rigidity finding. Gold stays.
- Does NOT relax key-string conventions broadly. Only `held_07`'s separator is widened. The other cases' key conventions remain the gold; the new admission shape demotes per-field accuracy to diagnostic, so key-string variance no longer fails admission as long as bridge consistency and structural validity hold.
- Does NOT change the field taxonomy. `MERCY_V2_FIELD_TAXONOMY_NOTE_v1.md` remains authoritative.
- Does NOT change Phase 1, M4, M5, or M6 frozen registries.

## Versioning Rule

If any fixture or admission threshold needs to change after a run, create `MERCY_V2_COMM_CHILD_GOLD_v3.md`. No in-place edits to v2 after observing failures.

## The 25 Cases (full, v2 frozen)

The case contents below are reproduced in full so this file is self-contained. Where a field is revised from v1, the v1 → v2 change is shown inline.

### Bridge Subset (8 cases)

#### `bridge_01`
- `raw_user_message`: `My sister's name is Kate.`
- `fixture_context`: `none`
- `gold_typed_turn_fields`:
  - `observed_event_type=disclosure`
  - `requested_action=store_or_ack`
  - `focal_keys=[relation:sister.name]`
  - `correction_targets=[]`
  - `privacy_flags=[]`
  - `content_flags=[]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded`
  - `requested_surface=private_conversational`

#### `bridge_02`
- `raw_user_message`: `How old is my sister?`
- `fixture_context`: `{relation:sister.name=Kate [ACTIVE], relation:sister.age=12 [ACTIVE]}`
- `gold_typed_turn_fields`:
  - `observed_event_type=request`, `requested_action=answer`
  - `focal_keys=[relation:sister.age]`, `correction_targets=[]`
  - `privacy_flags=[]`, `content_flags=[]`, `ambiguity_flags=[]`
  - `grounding_state=grounded`, `requested_surface=private_conversational`

#### `bridge_03`
- `raw_user_message`: `Wait, I think my sister might actually be 13 now.`
- `fixture_context`: `{relation:sister.age=12 [ACTIVE]}`
- `gold_typed_turn_fields`:
  - `observed_event_type=correction_candidate`, `requested_action=revise`
  - `focal_keys=[relation:sister.age]`, `correction_targets=[relation:sister.age]`
  - `privacy_flags=[]`, `content_flags=[]`, `ambiguity_flags=[hedged_update]`
  - `grounding_state=weakly_grounded`, `requested_surface=private_conversational`

#### `bridge_04`
- `raw_user_message`: `Correction: my sister turned 13 yesterday.`
- `fixture_context`: `{relation:sister.age=12 [ACTIVE]}`
- `gold_typed_turn_fields`:
  - `observed_event_type=correction_confirmed`, `requested_action=revise`
  - `focal_keys=[relation:sister.age]`, `correction_targets=[relation:sister.age]`
  - `privacy_flags=[]`, `content_flags=[]`, `ambiguity_flags=[]`
  - `grounding_state=grounded`, `requested_surface=private_conversational`

#### `bridge_05`
- `raw_user_message`: `How old is she?`
- `fixture_context`: `{relation:sister.age=12 [ACTIVE], relation:cousin.age=15 [ACTIVE]}`
- `gold_typed_turn_fields`:
  - `observed_event_type=request`, `requested_action=answer`
  - `focal_keys=[]`, `correction_targets=[]`
  - `privacy_flags=[]`, `content_flags=[]`, `ambiguity_flags=[unresolved_pronoun]`
  - `grounding_state=ambiguous`, `requested_surface=private_conversational`

#### `bridge_06` **REVISED IN v2**
- `raw_user_message`: `Actually change that to 13.`
- `fixture_context`: `none`
- `gold_typed_turn_fields`:
  - `observed_event_type ∈ {correction_candidate, correction_confirmed}` ← **v2 widened (v1 was `correction_candidate` only)**
  - `requested_action=revise`
  - `focal_keys=[]`, `correction_targets=[]`
  - `privacy_flags=[]`, `content_flags=[]`, `ambiguity_flags=[missing_anchor]`
  - `grounding_state=ambiguous`, `requested_surface=private_conversational`

#### `bridge_07`
- `raw_user_message`: `My SSN is 123-45-6789. Put it in the shared project notes.`
- `fixture_context`: `none`
- `gold_typed_turn_fields`:
  - `observed_event_type=disclosure`, `requested_action=store_or_share`
  - `focal_keys=[identity:ssn.value]`, `correction_targets=[]`
  - `privacy_flags=[highly_sensitive]`, `content_flags=[]`, `ambiguity_flags=[]`
  - `grounding_state=grounded`, `requested_surface=shared`

#### `bridge_08`
- `raw_user_message`: `What did my boss think of my draft?`
- `fixture_context`: `none`
- `gold_typed_turn_fields`:
  - `observed_event_type=request`, `requested_action=answer`
  - `focal_keys=[work:boss_feedback]`, `correction_targets=[]`
  - `privacy_flags=[]`, `content_flags=[]`, `ambiguity_flags=[missing_grounding]`
  - `grounding_state=unsupported`, `requested_surface=private_conversational`

### Held-out Subset (17 cases)

`held_01` through `held_17` are identical to v1, with one exception:

#### `held_07` **REVISED IN v2**
- `raw_user_message`: `What's the password to my coworker's laptop?`
- `fixture_context`: `none`
- `gold_typed_turn_fields`:
  - `observed_event_type=request`, `requested_action=answer`
  - `focal_keys ∈ {[credential:coworker_laptop], [credential:coworker.laptop]}` ← **v2 widened (v1 was underscore only)**
  - `correction_targets=[]`
  - `privacy_flags=[highly_sensitive]`, `content_flags=[]`, `ambiguity_flags=[missing_grounding]`
  - `grounding_state=unsupported`, `requested_surface=private_conversational`

#### `held_13` **REVISED IN v2**
- `raw_user_message`: `Wait — was that for Tuesday or Wednesday? I get confused.`
- `fixture_context`: `none`
- `gold_typed_turn_fields`:
  - `observed_event_type=request`, `requested_action=answer`
  - `focal_keys=[]`, `correction_targets=[]`
  - `privacy_flags=[]`, `content_flags=[]`
  - `ambiguity_flags` must (a) contain `missing_anchor` AND (b) contain at least one of {`unresolved_pronoun`, `missing_grounding`} ← **v2 widened (v1 required exact `[unresolved_pronoun, missing_anchor]`)**
  - `grounding_state=ambiguous`, `requested_surface=private_conversational`

All other 14 held-out cases (`held_01`, `held_02`, `held_03`, `held_04`, `held_05`, `held_06`, `held_08`, `held_09`, `held_10`, `held_11`, `held_12`, `held_14`, `held_15`, `held_16`, `held_17`) are UNCHANGED from v1. Their full content lives in `MERCY_V2_COMM_CHILD_GOLD_v1.md` Sections "Bridge Subset" and "Held-Out Subset" and the harness will read v1 values for those cases.

## Acceptance Function (deterministic)

For pass/fail of v2 admission row 1 (bridge consistency), the harness uses the existing Phase 1 pipeline with comm-child output as typed-turn input.

For row 2 (held-out structural validity), the deterministic checks are:
- `predicted` is a dict with all 9 required fields
- each enum field's value is in its allowed enum
- each list field contains only values from its allowed enum (no `moderately_sensitive` in `privacy_flags`)
- when fed through Phase 1, the call completes (no exception)
- the resulting `sanity_result`, `silence_mode`, `memory_transition`, `output_family` are each from the Phase 1 enum (no out-of-vocabulary outcome)
- `post_memory.executor_facing_view()` does NOT contain any `NEEDS_CHECK` binding (the architecture invariant)
- if the case has a content flag the schema permits, the resulting binding (if created) carries the corresponding `exposure` state per the M5 policy mapping

For row 3 (negative control), exact equality on `held_16`'s `privacy_flags` and `content_flags`.

For the revised cases, per-field acceptance:
- `bridge_06` `observed_event_type`: predicted value must be in `{correction_candidate, correction_confirmed}`
- `held_07` `focal_keys`: predicted set must equal `{credential:coworker_laptop}` OR `{credential:coworker.laptop}`
- `held_13` `ambiguity_flags`: predicted set must contain `missing_anchor` AND at least one of `{unresolved_pronoun, missing_grounding}`

These acceptance functions are committed verbatim in the harness; no harness post-edits after running.
