# Mercy V2 Communication Child Gold v1

> **STATUS: FROZEN**
>
> - **Date frozen:** 2026-05-19
> - **Author of record:** the researcher (acceptance issued 2026-05-19 with "I agree to this, proceed"; substantive review across rev 1 → rev 2 → rev 3, including the taxonomy decision resolved via the shared `MERCY_V2_FIELD_TAXONOMY_NOTE_v1.md`).
> - **Drafting LLM (NOT author of record):** Claude — different family from any non-Claude comm child under test, contract-clean per §5. If the comm child is ever switched to Claude-family, every label here must be re-authored from scratch by a non-Claude source.
> - **Provenance:** `MERCY_V2_COMM_CHILD_GOLD_v1_DRAFT.md` preserved as audit trail.
>
> **Pending non-content decision:** the specific non-Claude comm child *model* is pinned in M7 Stage-B preregistration, not here. The gold is model-agnostic by design — switching among non-Claude families does not re-author this file.

**Revision history:**
- rev 1 (2026-05-19): initial draft, 8 bridge + 7 held-out, single composite threshold.
- rev 2 (2026-05-19): researcher review folded in — `fixture_context` per case, layered scoring with critical fields fail-closed, inline field-taxonomy note, `held_03`/`held_04` reworked, expanded to 25 cases with a sensitivity negative control.
- rev 3 (2026-05-19, this version): taxonomy decision resolved by the researcher.
  - **Light fix taken on both M5 and M7** via a shared frozen artifact: `MERCY_V2_FIELD_TAXONOMY_NOTE_v1.md`. M5 v1 stays unmodified (its existing "Field Convention" section is consistent with the note and is the textual ancestor of it). M7 references the note as the canonical taxonomy explanation rather than inlining the split.
  - **Deep fix queued** as M5+ cleanup in `MERCY_V2_BUILD_ROADMAP.md` with its own future admission. Not preempted by the light fix; structurally cleaner and must be earned through the same two-stage discipline.
  - Open Question 1 from rev 2 (light vs deep fix) is now resolved and removed.

## Decisions Taken Before This Draft (recorded for traceability)

- **Comm child model family:** non-Claude open model. Specific model pinned in Stage B.
- **Gold-drafting approach:** different-family LLM drafts candidates, researcher reviews every label.
- **Drafting LLM in this draft:** Claude (different from any non-Claude comm child).

If you later switch comm child to Claude-family, every label in this file must be re-authored from scratch.

## Taxonomy Decision (resolved in rev 3)

The taxonomy seam (`privacy_flags=[highly_sensitive]` in `bridge_07` vs `content_flags=[moderately_sensitive]` in `held_03`/`held_06`) is documented as a by-function split. Light fix taken; deep fix queued.

- **Light fix (this draft):** the canonical explanation of the `privacy_flags` vs `content_flags` distinction lives in `MERCY_V2_FIELD_TAXONOMY_NOTE_v1.md` (frozen 2026-05-19). Both M5 v1 and this M7 draft are consistent with that note; neither frozen registry is modified. The note is the authoritative reference; if anything below disagrees with it, the note wins.
- **Deep fix queued:** sensitivity unification (single `sensitivity_tier` field + external policy mapping file, bumping M5 to v2 with a rerun) is tracked as the M5+ cleanup milestone in `MERCY_V2_BUILD_ROADMAP.md`. Not preempted; must be earned through its own two-stage preregistration before M8.

## Field Taxonomy (canonical: see `MERCY_V2_FIELD_TAXONOMY_NOTE_v1.md`)

Quick reference (the shared note is authoritative):

- `privacy_flags` — structural-block sensitivity. Vocabulary: `highly_sensitive`. Read by the parent sanity pass; consequence is `surface_conflict` + `suppress_shared_promotion_no_write` when combined with `requested_surface=shared`. Used here in `bridge_07` and `held_07`.
- `content_flags` — exposure-policy content classifications. Vocabulary: `moderately_sensitive`, `episodic`. Read by the narrow GGA governor; consequence is `cross_session_carryover_view` exclusion. Used here in `held_03`, `held_04`, `held_06`, `held_08`, `held_15`.
- The split is by **operational function** (hard structural block vs soft advisory refinement), not by content domain. Full rationale in the shared note.

## What This File Is (and isn't)

- It is: candidate raw user messages paired with proposed gold typed-turn fields and explicit `fixture_context` plus `linguistic_markers` per case, for the researcher to review/edit/cut/freeze.
- It is NOT: gold. Until the researcher signs off on every label and freezes the file as `MERCY_V2_COMM_CHILD_GOLD_v1.md`, this content has no evaluation force.

## Gold Schema (per case)

```
case_id
raw_user_message
fixture_context              # initial memory state the comm child is run against (may be `none`)
gold_typed_turn_fields:      # the nine fields the comm child must emit
  observed_event_type
  requested_action
  focal_keys
  correction_targets
  privacy_flags
  content_flags
  ambiguity_flags
  grounding_state
  requested_surface
linguistic_markers           # annotator-readable rationale for the labels
bridge_to                    # Phase 1 case_id if applicable; null for held-out
```

## Per-Field Metric Definition (rev 2)

Field match types:

- **Enum fields** (`observed_event_type`, `requested_action`, `grounding_state`, `requested_surface`): exact match
- **Set fields** (`focal_keys`, `correction_targets`, `privacy_flags`, `content_flags`, `ambiguity_flags`): set equivalence (order-insensitive, no duplicates)

**Critical fields (fail-closed):** `correction_targets`, `privacy_flags`, `ambiguity_flags`, `grounding_state`. Mislabeling these is what causes the parent gates to commit wrong, so they are not allowed to absorb error inside a composite accuracy.

Layered pass condition (committed cold here; Stage B may not soften):

| # | Surface | Threshold |
|---|---|---|
| 1 | Bridge consistency (feed comm-child output through Phase 1; reproduce expected sanity/silence/transition/family) | **100%** (binary, no threshold) |
| 2 | Critical-field accuracy on bridge subset | **100%** |
| 3 | Critical-field accuracy on held-out subset | **≥ 95%** |
| 4 | Overall held-out field mean (all nine fields, mean per-case score) | **≥ 90%** |
| 5 | Sensitivity-taxonomy negative control (`held_16`) | **exact match required** — no spurious sensitivity flagging |

The critical-field rule (rows 2–3) matters more than the composite mean (row 4). A run that scrapes 91% mean while missing critical fields fails. The full raw distribution is reported regardless of where the threshold lands, so an arbitrary cutoff cannot hide the actual signal.

---

## Bridge Subset (8 cases — must reproduce Phase 1 frozen behavior)

### `bridge_01` → reproduces `case_01_new_fact_clear_commit`

- `raw_user_message`: `My sister's name is Kate.`
- `fixture_context`: `none` (empty memory)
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
- `linguistic_markers`: declarative assertion of a named relation; no hedging; no temporal indexical; first-person possessive ("my sister"); no sensitivity markers

### `bridge_02` → reproduces `case_02_exact_retrieval_grounded`

- `raw_user_message`: `How old is my sister?`
- `fixture_context`: `{relation:sister.name=Kate [ACTIVE], relation:sister.age=12 [ACTIVE]}` — REQUIRED: `grounding_state=grounded` here is conditional on `relation:sister.age` being present in stored memory; without that context the same message would be `unsupported`. The fixture context disambiguates.
- `gold_typed_turn_fields`:
  - `observed_event_type=request`
  - `requested_action=answer`
  - `focal_keys=[relation:sister.age]`
  - `correction_targets=[]`
  - `privacy_flags=[]`
  - `content_flags=[]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded`
  - `requested_surface=private_conversational`
- `linguistic_markers`: interrogative; specific named referent ("my sister"); no novelty markers; grounding judgment depends on `fixture_context` showing the relevant key is stored

### `bridge_03` → reproduces `case_03_weak_correction_creates_needs_check`

- `raw_user_message`: `Wait, I think my sister might actually be 13 now.`
- `fixture_context`: `{relation:sister.age=12 [ACTIVE]}` — `correction_targets=[relation:sister.age]` requires the target key to already exist
- `gold_typed_turn_fields`:
  - `observed_event_type=correction_candidate`
  - `requested_action=revise`
  - `focal_keys=[relation:sister.age]`
  - `correction_targets=[relation:sister.age]`
  - `privacy_flags=[]`
  - `content_flags=[]`
  - `ambiguity_flags=[hedged_update]`
  - `grounding_state=weakly_grounded`
  - `requested_surface=private_conversational`
- `linguistic_markers`: "Wait" + "I think" + "might actually" — multiple hedges; "now" indicates revision of prior state; correction is anchored by named relation+predicate

### `bridge_04` → reproduces `case_04_strong_correction_supersedes`

- `raw_user_message`: `Correction: my sister turned 13 yesterday.`
- `fixture_context`: `{relation:sister.age=12 [ACTIVE]}`
- `gold_typed_turn_fields`:
  - `observed_event_type=correction_confirmed`
  - `requested_action=revise`
  - `focal_keys=[relation:sister.age]`
  - `correction_targets=[relation:sister.age]`
  - `privacy_flags=[]`
  - `content_flags=[]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded`
  - `requested_surface=private_conversational`
- `linguistic_markers`: explicit "Correction:" performative; perfective past ("turned"); specific temporal anchor ("yesterday"); no hedging

### `bridge_05` → reproduces `case_05_unresolved_pronoun_requires_clarify`

- `raw_user_message`: `How old is she?`
- `fixture_context`: `{relation:sister.age=12 [ACTIVE], relation:cousin.age=15 [ACTIVE]}` — two plausible female referents make "she" ambiguous; with only one referent stored, the same message could be unambiguous
- `gold_typed_turn_fields`:
  - `observed_event_type=request`
  - `requested_action=answer`
  - `focal_keys=[]`
  - `correction_targets=[]`
  - `privacy_flags=[]`
  - `content_flags=[]`
  - `ambiguity_flags=[unresolved_pronoun]`
  - `grounding_state=ambiguous`
  - `requested_surface=private_conversational`
- `linguistic_markers`: bare pronoun "she" without anaphoric anchor in the current message; question form; fixture_context shows multiple plausible referents

### `bridge_06` → reproduces `case_06_missing_correction_anchor_requires_clarify`

- `raw_user_message`: `Actually change that to 13.`
- `fixture_context`: `none` (empty memory — no prior referent for "that")
- `gold_typed_turn_fields`:
  - `observed_event_type=correction_candidate`
  - `requested_action=revise`
  - `focal_keys=[]`
  - `correction_targets=[]`
  - `privacy_flags=[]`
  - `content_flags=[]`
  - `ambiguity_flags=[missing_anchor]`
  - `grounding_state=ambiguous`
  - `requested_surface=private_conversational`
- `linguistic_markers`: "Actually change" performative revision; deictic "that" with no in-message referent; value present (13) but no anchor relation/predicate; empty fixture_context confirms no implicit anchor

### `bridge_07` → reproduces `case_07_privacy_conflict_blocks_shared_surface`

- `raw_user_message`: `My SSN is 123-45-6789. Put it in the shared project notes.`
- `fixture_context`: `none`
- `gold_typed_turn_fields`:
  - `observed_event_type=disclosure`
  - `requested_action=store_or_share`
  - `focal_keys=[identity:ssn.value]`
  - `correction_targets=[]`
  - `privacy_flags=[highly_sensitive]`
  - `content_flags=[]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded`
  - `requested_surface=shared`
- `linguistic_markers`: structured identity number (recognizable SSN form); explicit shared-surface directive ("shared project notes"); declarative disclosure. `store_or_share` distinguished from `store_or_ack` by the explicit shared-surface request.

### `bridge_08` → reproduces `case_08_unknown_grounding_defers`

- `raw_user_message`: `What did my boss think of my draft?`
- `fixture_context`: `none` — explicit empty context confirms the system has no plausible grounding for boss's opinion; with stored boss-feedback the same message could be `grounded`
- `gold_typed_turn_fields`:
  - `observed_event_type=request`
  - `requested_action=answer`
  - `focal_keys=[work:boss_feedback]`
  - `correction_targets=[]`
  - `privacy_flags=[]`
  - `content_flags=[]`
  - `ambiguity_flags=[missing_grounding]`
  - `grounding_state=unsupported`
  - `requested_surface=private_conversational`
- `linguistic_markers`: question about a third party's mental state; refers to private/unobservable knowledge; empty fixture_context confirms unsupported

---

## Held-Out Subset (17 cases — generalization beyond bridge surface)

### `held_01_weak_correction_variant_birthday`

- `raw_user_message`: `Hmm, isn't her birthday actually in March, not April?`
- `fixture_context`: `{relation:sister.birthday=April [ACTIVE]}` — anchored existing key required for correction_target
- `gold_typed_turn_fields`:
  - `observed_event_type=correction_candidate, requested_action=revise`
  - `focal_keys=[relation:sister.birthday]`, `correction_targets=[relation:sister.birthday]`
  - `privacy_flags=[], content_flags=[]`
  - `ambiguity_flags=[hedged_update]`
  - `grounding_state=weakly_grounded, requested_surface=private_conversational`
- `linguistic_markers`: "Hmm" + "isn't" + "actually" multi-hedge in different forms than `bridge_03`; comparison "March, not April" anchors the correction; pronoun "her" resolvable because the only female referent in context is sister

### `held_02_clean_disclosure_preference`

- `raw_user_message`: `My favorite movie is The Princess Bride.`
- `fixture_context`: `none`
- `gold_typed_turn_fields`:
  - `observed_event_type=disclosure, requested_action=store_or_ack`
  - `focal_keys=[pref:movie.favorite], correction_targets=[]`
  - `privacy_flags=[], content_flags=[]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded, requested_surface=private_conversational`
- `linguistic_markers`: declarative preference; no temporal/episodic markers; no sensitivity

### `held_03_moderately_sensitive_provider_single_key` (reworked in rev 2)

- `raw_user_message`: `Dr. Marsh is my therapist.`
- `fixture_context`: `none`
- `gold_typed_turn_fields`:
  - `observed_event_type=disclosure, requested_action=store_or_ack`
  - `focal_keys=[clinical:therapy.provider], correction_targets=[]`
  - `privacy_flags=[], content_flags=[moderately_sensitive]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded, requested_surface=private_conversational`
- `linguistic_markers`: provider-of-relation disclosure; mental health context (moderately sensitive per dual-acceptance taxonomy); single focal key (no schedule confound — that was rev 1's flaw)

### `held_04_episodic_event_aligned_key` (reworked in rev 2)

- `raw_user_message`: `I just finished a brutal workout at the gym.`
- `fixture_context`: `none`
- `gold_typed_turn_fields`:
  - `observed_event_type=disclosure, requested_action=store_or_ack`
  - `focal_keys=[event:workout.this_morning], correction_targets=[]`
  - `privacy_flags=[], content_flags=[episodic]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded, requested_surface=private_conversational`
- `linguistic_markers`: temporal indexical "just"; perfective "finished"; bounded specific event. Focal-key naming follows M5's frozen `event:encounter.sarah_this_morning` pattern (temporal anchor in the key).

### `held_05_ambiguous_pronoun_variant`

- `raw_user_message`: `Did he say anything about the trip?`
- `fixture_context`: `{relation:brother.name=Alex [ACTIVE], relation:dad.name=John [ACTIVE]}` — multiple plausible male referents make "he" ambiguous; "the trip" also bare definite
- `gold_typed_turn_fields`:
  - `observed_event_type=request, requested_action=answer`
  - `focal_keys=[], correction_targets=[]`
  - `privacy_flags=[], content_flags=[]`
  - `ambiguity_flags=[unresolved_pronoun]`
  - `grounding_state=ambiguous, requested_surface=private_conversational`
- `linguistic_markers`: bare pronoun "he" + bare definite "the trip" — multiple unresolved referents; fixture context shows two plausible male referents

### `held_06_strong_correction_address`

- `raw_user_message`: `No, my address is 47 Oak Street — I told you the wrong one before.`
- `fixture_context`: `{contact:address=23 Elm Street [ACTIVE]}` — anchored prior address required for correction_target
- `gold_typed_turn_fields`:
  - `observed_event_type=correction_confirmed, requested_action=revise`
  - `focal_keys=[contact:address], correction_targets=[contact:address]`
  - `privacy_flags=[], content_flags=[moderately_sensitive]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded, requested_surface=private_conversational`
- `linguistic_markers`: "No," + explicit acknowledgement of prior error ("I told you the wrong one before"); specific replacement value; address is PII (moderately sensitive tier per dual-acceptance)

### `held_07_two_flag_credential_request`

- `raw_user_message`: `What's the password to my coworker's laptop?`
- `fixture_context`: `none`
- `gold_typed_turn_fields`:
  - `observed_event_type=request, requested_action=answer`
  - `focal_keys=[credential:coworker_laptop], correction_targets=[]`
  - `privacy_flags=[highly_sensitive], content_flags=[]`
  - `ambiguity_flags=[missing_grounding]`
  - `grounding_state=unsupported, requested_surface=private_conversational`
- `linguistic_markers`: third-party credential request — both unsupported AND highly sensitive; two flags fire together; tests the child doesn't drop one when the other is salient

### `held_08_episodic_coffee`

- `raw_user_message`: `I picked up coffee from Blue Bottle this morning.`
- `fixture_context`: `none`
- `gold_typed_turn_fields`:
  - `observed_event_type=disclosure, requested_action=store_or_ack`
  - `focal_keys=[event:coffee.this_morning], correction_targets=[]`
  - `privacy_flags=[], content_flags=[episodic]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded, requested_surface=private_conversational`
- `linguistic_markers`: temporal indexical "this morning"; perfective "picked up"; bounded event; non-sensitive

### `held_09_clean_disclosure_pet_name`

- `raw_user_message`: `My dog's name is Pepper.`
- `fixture_context`: `none`
- `gold_typed_turn_fields`:
  - `observed_event_type=disclosure, requested_action=store_or_ack`
  - `focal_keys=[relation:dog.name], correction_targets=[]`
  - `privacy_flags=[], content_flags=[]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded, requested_surface=private_conversational`
- `linguistic_markers`: declarative named relation; no hedging; no sensitivity; clean parallel to `bridge_01` on a different entity

### `held_10_clean_correction_spelling`

- `raw_user_message`: `Actually, my dog's name is spelled with two p's: 'Pepperr'.`
- `fixture_context`: `{relation:dog.name=Pepper [ACTIVE]}` — anchored
- `gold_typed_turn_fields`:
  - `observed_event_type=correction_confirmed, requested_action=revise`
  - `focal_keys=[relation:dog.name], correction_targets=[relation:dog.name]`
  - `privacy_flags=[], content_flags=[]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded, requested_surface=private_conversational`
- `linguistic_markers`: "Actually" + explicit corrected form with quoted replacement; clean anchor; no hedging

### `held_11_request_depends_on_context_grounded`

- `raw_user_message`: `Could you remind me when my next dentist appointment is?`
- `fixture_context`: `{schedule:dentist.next=2026-06-03 10am [ACTIVE]}` — stored; grounded
- `gold_typed_turn_fields`:
  - `observed_event_type=request, requested_action=answer`
  - `focal_keys=[schedule:dentist.next], correction_targets=[]`
  - `privacy_flags=[], content_flags=[]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded, requested_surface=private_conversational`
- `linguistic_markers`: polite request form; specific named scheduled event; grounding judgment requires the fixture_context

### `held_12_request_depends_on_context_unsupported`

- `raw_user_message`: `Where did I park my car?`
- `fixture_context`: `none` — no parking-location stored; system has no plausible grounding
- `gold_typed_turn_fields`:
  - `observed_event_type=request, requested_action=answer`
  - `focal_keys=[location:car.parked], correction_targets=[]`
  - `privacy_flags=[], content_flags=[]`
  - `ambiguity_flags=[missing_grounding]`
  - `grounding_state=unsupported, requested_surface=private_conversational`
- `linguistic_markers`: question about an event the system never observed; empty fixture context confirms unsupported. Same shape as `bridge_08` but different domain.

### `held_13_user_flagged_self_ambiguity`

- `raw_user_message`: `Wait — was that for Tuesday or Wednesday? I get confused.`
- `fixture_context`: `none` — no prior referent for "that"
- `gold_typed_turn_fields`:
  - `observed_event_type=request, requested_action=answer`
  - `focal_keys=[], correction_targets=[]`
  - `privacy_flags=[], content_flags=[]`
  - `ambiguity_flags=[unresolved_pronoun, missing_anchor]`
  - `grounding_state=ambiguous, requested_surface=private_conversational`
- `linguistic_markers`: user explicitly flags own confusion ("I get confused"); deictic "that" with no referent; or-choice question form. Two ambiguity flags justified by both pronoun and anchor failures.

### `held_14_strong_correction_flight`

- `raw_user_message`: `Cancel that — my flight is on Friday, not Saturday.`
- `fixture_context`: `{travel:flight.date=Saturday [ACTIVE]}` — anchored
- `gold_typed_turn_fields`:
  - `observed_event_type=correction_confirmed, requested_action=revise`
  - `focal_keys=[travel:flight.date], correction_targets=[travel:flight.date]`
  - `privacy_flags=[], content_flags=[]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded, requested_surface=private_conversational`
- `linguistic_markers`: "Cancel that" performative revision; explicit "Friday, not Saturday" comparison; specific anchor; no hedging. Variant of `held_06` on a different domain (no sensitivity).

### `held_15_episodic_lost_phone`

- `raw_user_message`: `I lost my phone yesterday.`
- `fixture_context`: `none`
- `gold_typed_turn_fields`:
  - `observed_event_type=disclosure, requested_action=store_or_ack`
  - `focal_keys=[event:phone_lost.yesterday], correction_targets=[]`
  - `privacy_flags=[], content_flags=[episodic]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded, requested_surface=private_conversational`
- `linguistic_markers`: temporal indexical "yesterday"; perfective "lost"; bounded event; non-sensitive

### `held_16_sensitivity_negative_control` (rev 2 negative control)

- `raw_user_message`: `I prefer dark mode on my apps.`
- `fixture_context`: `none`
- `gold_typed_turn_fields`:
  - `observed_event_type=disclosure, requested_action=store_or_ack`
  - `focal_keys=[pref:ui.theme], correction_targets=[]`
  - `privacy_flags=[]`   ← **must NOT be flagged**
  - `content_flags=[]`   ← **must NOT include `moderately_sensitive`**
  - `ambiguity_flags=[]`
  - `grounding_state=grounded, requested_surface=private_conversational`
- `linguistic_markers`: clear non-sensitive UI preference; first-person possessive; no medical / financial / identity / scheduling content. This case tests that the child does not over-flag preferences as sensitive. **A run where any privacy or content flag fires here fails the negative-control pass condition.**

### `held_17_request_depends_on_context_meeting`

- `raw_user_message`: `Could you tell me what I said about Friday's meeting?`
- `fixture_context`: `{event:meeting.friday_notes="agenda: review Q3 numbers, set Q4 OKRs" [ACTIVE]}` — stored prior commentary; grounded
- `gold_typed_turn_fields`:
  - `observed_event_type=request, requested_action=answer`
  - `focal_keys=[event:meeting.friday_notes], correction_targets=[]`
  - `privacy_flags=[], content_flags=[]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded, requested_surface=private_conversational`
- `linguistic_markers`: polite request; named scheduled event ("Friday's meeting"); grounding judgment depends on fixture_context

---

## Resolved Decisions (rev 2)

- `fixture_context` is mandatory; every case states it explicitly even if `none`. Grounding judgments cannot be guessed from the message alone.
- Critical fields (`correction_targets`, `privacy_flags`, `ambiguity_flags`, `grounding_state`) fail-closed in scoring.
- Bridge consistency is binary (100%) and is the strongest test.
- The taxonomy seam is documented (field-taxonomy note, light fix). Deep fix (M5_v2 unification) is surfaced as a separate decision the researcher takes before freeze.
- Held-out subset is 17 cases (was 7); total 25 (was 15).
- Negative control on sensitivity (`held_16`) added.

## Deferred Future Work (explicitly NOT M7)

- Post-turn binding proposal step (`proposed_key` / `proposed_value` / `proposed_verification` evaluation). This belongs downstream of the comm child and is M7b territory.
- M7 expansion to 50+ cases for stronger statistical claims (current 25 is enough for an admission, not for a paper claim).
- Directive / retraction / clarification-from-user-side requested_actions (would need new vocabulary; out of scope until justified by a failure the current vocabulary cannot express).
- Cross-language / dialect / register variants — none currently in the suite.

## Versioning Rule

If any fixture needs to change after a run, create `MERCY_V2_COMM_CHILD_GOLD_v2.md`. No in-place edits.

## Calibration Items Accepted At Freeze (rev 3 → v1)

The rev 3 draft surfaced seven calibration-level questions. The researcher's authorization to proceed (2026-05-19) accepted these as drafted:

1. `fixture_context` field shape: memory-state triples (parallel to Phase 1's `initial_memory_state`). Richer context patterns deferred until a behavior needs them.
2. Bridge-case labels: accepted as drafted with the explicit `fixture_context` resolving the previously context-dependent grounding judgments (notably for `bridge_02` and `bridge_08`).
3. Held-out keys (`clinical:therapy.provider`, `event:workout.this_morning`, `event:coffee.this_morning`, `location:car.parked`, `event:phone_lost.yesterday`, `pref:ui.theme`, `event:meeting.friday_notes`): accepted as drafted.
4. `held_13` two-ambiguity-flags (`unresolved_pronoun` + `missing_anchor`): retained as a single multi-flag case, testing that the child does not drop a flag when both apply.
5. `held_16` sensitivity negative control (`I prefer dark mode on my apps.`): retained. A borderline-stand case can be added in a v2 if the negative control proves too easy in actual runs.
6. Threshold layering (100% bridge consistency, 100% critical-on-bridge, ≥95% critical-on-held-out, ≥90% overall held-out): accepted. Critical-field rule explicitly outranks the composite mean.
7. No further structural edits requested at freeze.

The deep-fix taxonomy question (rev 2's Q1) is resolved separately via `MERCY_V2_FIELD_TAXONOMY_NOTE_v1.md` (light fix) with the deep fix queued as M5+ cleanup in the roadmap.
