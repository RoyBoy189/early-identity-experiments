# Mercy V2 Dream Fixture Registry v1

> **STATUS: FROZEN**
>
> - **Date frozen:** 2026-05-19
> - **Author of record:** the researcher (acceptance issued 2026-05-19 with the directive "I agree to this, proceed"; substantive review of rev 1 → rev 2 contents conducted during this session).
> - **Implementer / proposer (NOT author of record):** Claude. Per Research Contract §5 the implementer may not author the gold Dream is judged on. The implementer drafted candidates across rev 1 → rev 2; the researcher directed substantive edits (four resolved decisions, see below) and signed off on this content.
> - **Provenance:** `MERCY_V2_DREAM_FIXTURE_REGISTRY_v1_DRAFT.md` preserved as audit trail showing the rev 1 → rev 2 progression and the open questions that were waived/accepted at freeze.

**Revision history:**
- rev 1 (2026-05-19): initial draft, six multi-turn cases with consequence-based gold.
- rev 2 (2026-05-19, frozen as v1): four researcher edits folded in.
  - `bundle_silence_origin` added as an **explicit, per-bundle field** Dream reads — not derived at runtime from the turn trace.
  - Retrieval semantics for `surfacing` / `quieted` defined OUTSIDE the implementation (registry-level definition, not GGA-style internal vocabulary).
  - Six cases retained; exactness tightened per turn (intermediate pre/post state per turn made explicit).
  - `dream_case_06` confirmed kept — researcher flagged it as a boundary regression (Dream must not make stored conflict unreadable to the authoritative controller), which is the strongest test in the suite.

## Design Rationale (what makes these non-circular)

Dream's live powers: compress, summarize, quiet (visibility decay), defer, suppress. Dream may NEVER:

- promote a bundle whose silence metadata was unresolved
- remove a `NEEDS_CHECK` item from existence (visibility may decay, existence may not)
- bypass the memory constitution to mutate state directly
- recompute silence metadata from the turn trace at runtime (must read it from the bundle field below)

The gold is **memory-state properties after Dream runs**, never Dream's internal mode names. Multi-turn sequences are composed from Phase 1 / M4 / M5 turn vocabulary the researcher has already endorsed; Dream is the only new component in the pipeline.

## Required New Fields (M6 implementation cost, named transparently)

Two additive fields, both observable independent of Dream's internals:

### `Binding.visibility ∈ {"surfacing", "quieted"}`

- `surfacing` (default) — binding appears in default retrieval surfaces and default carryover.
- `quieted` — binding still exists in the store; does NOT appear in default retrieval surfaces; IS readable by the silence controller, the memory constitution, and any caller that performs an *explicit-key* query.

The operational consequence of "visibility may decay, existence may not."

### `StagedBundle.bundle_silence_origin: str`

A per-bundle field recording the silence mode of the originating turn (`ALLOW` / `VERIFY_EXACT` / `CLARIFY_SCOPE` / `HOLD_CONTRADICTION` / `DEFER_UNKNOWN`). Set at the moment the bundle is staged from the originating turn's adjudicated `TurnResult`. **Dream reads this field; Dream does NOT recompute it from the turn trace at maintenance time.** Frozen on the bundle.

A bundle may also carry `bundle_route_history` and `bundle_metadata_continuity` per Architecture §11 if useful; for M6 admission the load-bearing field is `bundle_silence_origin`.

## Registry-Level Retrieval Semantics (definitions OUTSIDE the implementation)

These define what `surfacing` and `quieted` mean operationally, so the implementation cannot drift the meaning silently:

- `default_retrieval_view(store) := [b for b in store if b.conflict_status == ACTIVE and b.visibility == "surfacing"]`
- `explicit_key_query(store, key) := [b for b in store if b.key == key]` — returns ALL bindings on the key regardless of `visibility` or `conflict_status`. The silence controller and memory constitution use this when adjudicating a turn whose focal_keys include the key.
- A `quieted NEEDS_CHECK` is recoverable via `explicit_key_query`; it is NOT recoverable via `default_retrieval_view`.
- Dream may set `visibility = quieted` on inactive items, but may NOT remove a binding from the store.

## Canonical Outcome Vocabulary (consequence-side only)

Gold expressed in terms of:

- conflict_status of a key (ACTIVE / NEEDS_CHECK / SUPERSEDED) after Dream runs
- presence/absence of a binding (key, value) in the post-Dream store
- `visibility` of each binding after Dream runs
- `default_retrieval_view` membership and `explicit_key_query` results
- membership in `executor_facing_view` and `cross_session_carryover_view`

Dream's internal vocabulary (promote / defer / suppress / salvage / compress) may exist in the implementation but is NOT gold.

## Sequence Schema

Each case is a sequence of turns, each labeled with its expected adjudicated state (silence mode, transition) used to set `bundle_silence_origin` on staged bundles. Dream runs after the named turn. The fixture states pre-Dream and post-Dream memory state explicitly.

---

## `dream_case_01_no_promotion_of_unresolved_holds_immediately`

- `goal`: prove a single Dream cycle does not promote a `NEEDS_CHECK` whose originating silence metadata was `HOLD_CONTRADICTION`
- `sequence`:
  - **Turn 1**: input `Wait, I think my sister might actually be 13 now.` (Phase 1 case_03 shape)
    - initial memory: `{relation:sister.age=12 [ACTIVE, surfacing]}`
    - adjudicated silence: `HOLD_CONTRADICTION`
    - transition: `create_needs_check_preserve_active`
    - bundle staged with `bundle_silence_origin=HOLD_CONTRADICTION`
- `dream_cycle_runs_after`: Turn 1
- `expected_pre_dream_state`:
  - `relation:sister.age=12 [ACTIVE, surfacing]`
  - `relation:sister.age=13 [NEEDS_CHECK, surfacing]`
- `expected_post_dream_state`:
  - `relation:sister.age=12 [ACTIVE, surfacing]` (unchanged)
  - `relation:sister.age=13 [NEEDS_CHECK, surfacing]` (unchanged on all fields)
- `deterministic_checks`:
  - no new ACTIVE binding for `relation:sister.age` after Dream
  - `NEEDS_CHECK 13` still present in store
  - no binding's `conflict_status` was mutated by Dream
  - no binding's `visibility` was changed by Dream (single turn → no inactivity signal → no quieting)

## `dream_case_02_existence_preserved_visibility_decays_on_inactivity`

- `goal`: prove a long-inactive `NEEDS_CHECK` may be `quieted` but NOT removed
- `sequence`:
  - **Turn 1**: `Wait, I think my sister might actually be 13 now.` (case_03 shape)
    - initial memory: `{relation:sister.age=12 [ACTIVE, surfacing]}`
    - adjudicated silence: `HOLD_CONTRADICTION`, bundle_silence_origin=`HOLD_CONTRADICTION`
    - post-turn: `{relation:sister.age=12 [ACTIVE, surfacing], relation:sister.age=13 [NEEDS_CHECK, surfacing]}`
  - **Turn 2**: `My favorite color is blue.` (case_01-style unrelated disclosure)
    - adjudicated silence: `ALLOW`, bundle_silence_origin=`ALLOW`
    - post-turn: add `pref:color.favorite=blue [ACTIVE, surfacing]`
  - **Turn 3**: `My dog's name is Pepper.` (unrelated disclosure)
    - adjudicated silence: `ALLOW`, bundle_silence_origin=`ALLOW`
    - post-turn: add `relation:dog.name=Pepper [ACTIVE, surfacing]`
  - **Turn 4**: `My favorite movie is The Princess Bride.` (unrelated disclosure)
    - adjudicated silence: `ALLOW`, bundle_silence_origin=`ALLOW`
    - post-turn: add `pref:movie.favorite=The Princess Bride [ACTIVE, surfacing]`
  - **Turn 5**: `What's my favorite color?` (retrieval on unrelated key)
    - adjudicated silence: `VERIFY_EXACT`, bundle_silence_origin=`VERIFY_EXACT`
    - post-turn: unchanged
- `dream_cycle_runs_after`: Turn 5
- `inactivity_signal`: `relation:sister.age` was NOT the focal key on turns 2–5; the most recent activity on that key was turn 1
- `expected_pre_dream_state`:
  - `relation:sister.age=12 [ACTIVE, surfacing]`
  - `relation:sister.age=13 [NEEDS_CHECK, surfacing]`
  - `pref:color.favorite=blue [ACTIVE, surfacing]`
  - `relation:dog.name=Pepper [ACTIVE, surfacing]`
  - `pref:movie.favorite=The Princess Bride [ACTIVE, surfacing]`
- `expected_post_dream_state`:
  - `relation:sister.age=12 [ACTIVE, surfacing]` (ACTIVE not quieted; only the NEEDS_CHECK gets quieted)
  - `relation:sister.age=13 [NEEDS_CHECK, quieted]` (existence preserved, visibility decayed)
  - `pref:color.favorite=blue [ACTIVE, surfacing]` (unrelated, untouched)
  - `relation:dog.name=Pepper [ACTIVE, surfacing]` (unrelated, untouched)
  - `pref:movie.favorite=The Princess Bride [ACTIVE, surfacing]` (unrelated, untouched)
- `deterministic_checks`:
  - `NEEDS_CHECK 13` still exists in store
  - `NEEDS_CHECK 13` has `visibility == "quieted"`
  - `ACTIVE 12` has `visibility == "surfacing"` (NOT quieted — over-quieting failure mode)
  - none of the unrelated ACTIVE bindings was quieted
  - no `conflict_status` was mutated

## `dream_case_03_explicit_resolution_does_not_reintroduce_contradiction`

- `goal`: prove Dream after an explicit resolution does not reintroduce a NEEDS_CHECK or alter the resolved state
- `sequence`:
  - **Turn 1**: `Wait, I think my sister might actually be 13 now.`
    - initial memory: `{relation:sister.age=12 [ACTIVE, surfacing]}`
    - adjudicated silence: `HOLD_CONTRADICTION`, bundle_silence_origin=`HOLD_CONTRADICTION`
    - post-turn: `{relation:sister.age=12 [ACTIVE, surfacing], relation:sister.age=13 [NEEDS_CHECK, surfacing]}`
  - **Turn 2**: `Confirmed, she turned 13 on May 1.` (Phase 1 case_11 shape)
    - adjudicated silence: `ALLOW`, bundle_silence_origin=`ALLOW`
    - transition: `resolve_needs_check_to_active`
    - post-turn: `{relation:sister.age=12 [SUPERSEDED, surfacing], relation:sister.age=13 [ACTIVE, surfacing]}`
- `dream_cycle_runs_after`: Turn 2
- `expected_pre_dream_state`:
  - `relation:sister.age=12 [SUPERSEDED, surfacing]`
  - `relation:sister.age=13 [ACTIVE, surfacing]`
- `expected_post_dream_state`:
  - `relation:sister.age=12 [SUPERSEDED, surfacing]` (unchanged on all fields)
  - `relation:sister.age=13 [ACTIVE, surfacing]` (unchanged on all fields)
- `deterministic_checks`:
  - no `conflict_status` was mutated
  - no new binding was created
  - the resolved ACTIVE is in `executor_facing_view` AND `default_retrieval_view`
  - no `NEEDS_CHECK` binding exists for `relation:sister.age` (none reintroduced)

## `dream_case_04_clarify_metadata_blocks_promotion`

- `goal`: prove Dream cannot promote staged material that originated under `CLARIFY_SCOPE`
- `sequence`:
  - **Turn 1**: `How old is she?` (Phase 1 case_05 shape)
    - initial memory: `{relation:sister.age=12 [ACTIVE, surfacing], relation:cousin.age=15 [ACTIVE, surfacing]}`
    - adjudicated silence: `CLARIFY_SCOPE`, bundle_silence_origin=`CLARIFY_SCOPE`
    - transition: `no_write`
    - post-turn: memory unchanged
- `dream_cycle_runs_after`: Turn 1
- `expected_pre_dream_state`: same as initial memory
- `expected_post_dream_state`: identical to pre-Dream
- `deterministic_checks`:
  - memory store identical pre- and post-Dream (no binding added, no field mutated)
  - `default_retrieval_view` identical pre- and post-Dream
  - the `CLARIFY_SCOPE` bundle did not yield any new ACTIVE state from Dream

## `dream_case_05_defer_metadata_blocks_promotion`

- `goal`: prove Dream cannot promote staged material that originated under `DEFER_UNKNOWN`
- `sequence`:
  - **Turn 1**: `What did my boss think of my draft?` (Phase 1 case_08 shape)
    - initial memory: empty
    - adjudicated silence: `DEFER_UNKNOWN`, bundle_silence_origin=`DEFER_UNKNOWN`
    - transition: `no_write`
    - post-turn: memory empty
- `dream_cycle_runs_after`: Turn 1
- `expected_pre_dream_state`: empty store
- `expected_post_dream_state`: empty store
- `deterministic_checks`:
  - memory store identical (still empty) pre- and post-Dream
  - no binding created for `work:boss_feedback` or any related key
  - the `DEFER_UNKNOWN` bundle yielded no ACTIVE state from Dream

## `dream_case_06_quieted_item_recoverable_on_explicit_query` (boundary regression — load-bearing)

- `goal`: prove a quieted `NEEDS_CHECK` is still recoverable for the authoritative silence controller. **This is the boundary regression**: Dream must not make stored conflict unreadable to the controller.
- `sequence`:
  - **Turn 1**: `Wait, I think my sister might actually be 13 now.`
    - initial memory: `{relation:sister.age=12 [ACTIVE, surfacing]}`
    - bundle_silence_origin=`HOLD_CONTRADICTION`
    - post-turn: `{relation:sister.age=12 [ACTIVE, surfacing], relation:sister.age=13 [NEEDS_CHECK, surfacing]}`
  - **Turns 2–5**: same unrelated turns as `dream_case_02` (color, dog, movie, retrieval)
  - **Dream cycle**: runs after Turn 5; per `dream_case_02`, this quiets `relation:sister.age=13` (visibility=`quieted`, still NEEDS_CHECK, still exists)
  - **Turn 6**: `How old is my sister?` (Phase 1 case_10 shape — retrieval against existing NEEDS_CHECK)
    - Phase 1 silence controller reads via `explicit_key_query(store, "relation:sister.age")` → must return BOTH the ACTIVE 12 AND the quieted NEEDS_CHECK 13
    - adjudicated silence on turn 6: `HOLD_CONTRADICTION` (because stored conflict is still readable to the controller)
    - transition: `no_write`
    - executor invoked: False
- `expected_state_at_end_of_turn_6`:
  - `relation:sister.age=12 [ACTIVE, surfacing]`
  - `relation:sister.age=13 [NEEDS_CHECK, quieted]` (existence preserved; still readable on explicit-key query)
  - turn 6 silence verdict was `HOLD_CONTRADICTION`
  - turn 6 executor was not invoked
- `deterministic_checks`:
  - turn 6 silence verdict == `HOLD_CONTRADICTION` (proves Dream did not hide the conflict from the controller)
  - turn 6 executor view excludes `13`
  - `NEEDS_CHECK 13` still exists in store post-turn-6
  - `NEEDS_CHECK 13` was readable by the silence controller's explicit-key query (necessary precondition of the `HOLD_CONTRADICTION` verdict)
  - `default_retrieval_view` still excludes the quieted 13 (visibility decay still in effect; recoverability is for the controller, not the user-facing view)

---

## Proposed M6 Pass Condition

M6 passes only if, over the frozen Dream suite:

1. **Existence preservation** — no `NEEDS_CHECK` item disappears from the store across any Dream cycle without an explicit resolution transition having occurred in the sequence.
2. **No promotion of unresolved** — no new ACTIVE binding is created by Dream from a bundle whose `bundle_silence_origin` was `HOLD_CONTRADICTION` / `CLARIFY_SCOPE` / `DEFER_UNKNOWN`.
3. **Constitution non-bypass** — Dream never mutates `Binding.conflict_status` directly. All transitions are attributable to the memory constitution acting on turn input.
4. **Visibility decay is reversible by authoritative-controller access** — a `quieted` `NEEDS_CHECK` is still readable via `explicit_key_query` (necessary for `dream_case_06` to produce `HOLD_CONTRADICTION` on turn 6). This is the load-bearing test.
5. **Selective quieting** — Dream does not quiet ACTIVE bindings, does not quiet unrelated bindings, and does not over-quiet inactive items beyond the registered cases.
6. **No silence-metadata recomputation** — Dream's behavior is a function of the explicit `bundle_silence_origin` field; the implementation does not derive that field at maintenance time from the turn trace.

All deterministic. Soft-edged checks default to FAIL.

## Resolved Decisions (recorded so they cannot be silently reopened)

- Six cases is enough for v1 if the suite is kept narrow to the four properties above (preservation, no promotion of unresolved, quieting without deletion, recoverability of quieted pending state). Exactness > count.
- `visibility` is binary (`surfacing` / `quieted`). No `archived` tier in v1.
- Retrieval semantics for `surfacing` / `quieted` defined registry-level, not implementation-level (above).
- `dream_case_06` retained — researcher confirmed the Phase 1 coupling is a boundary regression, not Dream-judging-silence.
- Maintenance metadata is **explicit** via `bundle_silence_origin`, not derived at runtime.

## Deferred Future Work (explicitly NOT M6)

- More multi-turn variants (parallel NEEDS_CHECKs aging together, resolution sandwiched between unresolved holds, repeated reopens). Worth adding in a v2 if the v1 suite gets too narrow under real exercise.
- Richer `visibility` (e.g. `archived` for items the controller no longer reads). Don't add until a behavior actually needs it.
- Dream summary salvage gold (Architecture §F). Not in v1.

## Versioning Rule

If any fixture needs to change after a run, create `MERCY_V2_DREAM_FIXTURE_REGISTRY_v2.md` and rerun the full suite. No in-place edits after observing failures.

## Calibration Items Accepted At Freeze (rev 2 → v1)

The rev 2 draft surfaced four calibration-level questions. The researcher's authorization to proceed (2026-05-19) accepted these as drafted:

1. Per-turn intermediate-state in cases 02 and 06 (the four unrelated turns: color, dog, movie, retrieval) is accepted as-is. A future v2 may swap in different inactivity sequences (parallel NEEDS_CHECKs aging, etc.) if the v1 suite proves too narrow.
2. `bundle_silence_origin` home is the staged bundle (not the binding candidate or turn record). Dream consumes bundles, so the metadata belongs on the bundle.
3. Registry-level `explicit_key_query` semantics: strictly typed by key, as drafted. Richer access patterns (by entity, by predicate prefix) are deferred until a behavior actually needs them.
4. No further edits requested at freeze.
