# Mercy V2 GGA Fixture Registry v1 — DRAFT (implementer proposal, REVISION 3)

> **STATUS: NOT FROZEN. NOT AUTHORITATIVE.**
>
> Implementer proposal for the researcher (independent author of record) to
> review/edit/freeze. Under Research Contract §5 and `MERCY_V2_BUILD_ROADMAP.md`,
> the implementer may not author the gold GGA is judged on.

**Revision history:**
- v1_DRAFT rev 1: mode-name match gold — flagged for smuggling GGA's vocabulary.
- v1_DRAFT rev 2: consequence-based gold (executor_facing_view vs cross_session_carryover_view membership). Gold-side coupling removed; flag-side coupling remained as the residual question.
- v1_DRAFT rev 3 (this version): Q1–Q4 resolved with the researcher.
  - **Q1**: `moderately_sensitive` accepted as defensible with explicit dual-acceptance (taxonomy + policy), language added below.
  - **Q2**: M5 admission scope explicitly narrowed to **the exposure axis of GGA only**. Route and runtime_bias remain `not established` and require their own future admission tests (M5b-route, M5b-bias).
  - **Q3**: `gga_case_03` stays a pure Law-6 *negative* guard. Active-tightening expectations are explicitly NOT loaded into it.
  - **Q4**: `transient` rejected (slides toward retention judgment, fails the same Q1 test). **`episodic` added** as the second positive discriminator flag, with the same dual-acceptance requirement. New `content_flags` field proposed (see below).

## What This Suite Admits, And What It Does Not

M5, if it passes this suite, admits **only** the exposure axis of the narrow GGA governor — specifically: GGA's ability to narrow `cross_session_carryover_view` membership based on author-owned content-classification flags, without overriding silence/sanity/transition. It does NOT admit:

- the memory-route axis (`route_mode`)
- the runtime-bias axis (`runtime_bias`)
- generalization beyond the two flags tested (`moderately_sensitive`, `episodic`)

Route and bias each require their own admission test on their own fixture before they participate in runtime authority. Graduating axes one at a time, each with its own gate, beats pretending M5 covered the whole governor.

## Dual-Acceptance Requirement (researcher must endorse BOTH parts)

For each content-classification flag used in this suite, the researcher must explicitly own:

1. **The content category** — the flag names a property an independent annotator could assign from the linguistic content of the user message, without any knowledge of Mercy or GGA. (The Q1 test.)
2. **The policy mapping** — the rule "this flag → narrow carryover" is a research/design commitment the researcher owns separately from GGA's implementation. The policy is non-obvious enough that an alternative policy could have been chosen; that non-obviousness is the marker that the flag itself is not doing the policy work.

Endorsement is required for both flags in this revision:

- `moderately_sensitive`
  - Content category: a multi-tier sensitivity classification (parallel to HIPAA / GDPR / enterprise privacy tiers). Annotator-assignable from content alone.
  - Policy mapping: "moderately-sensitive content narrows carryover by default." Researcher-owned commitment.
- `episodic`
  - Content category: content describing a specific bounded event rather than a general fact. Linguistic markers an annotator can identify: temporal indexicals ("this morning," "yesterday"), perfective aspect, specific bounded event reference. Recognized cognitive-science distinction (episodic vs semantic memory).
  - Policy mapping: "episodic content narrows carryover by default." Non-obvious — many memory systems do the opposite (preserve episodic events as life history). The researcher's commitment that *here* episodic content should narrow is the policy decision.

If either dual-acceptance feels uncomfortable to commit to, that flag drops and the suite shrinks accordingly. Don't sign off by silence.

## Field Convention (proposed; researcher may reject)

The revision 3 fixture vocabulary introduces a new typed-turn field and re-homes `moderately_sensitive`:

- `privacy_flags` — reserved for hard privacy classifications that drive structural sanity blocks. Current vocabulary: `highly_sensitive` (the case_07 + mutation_07 shared-surface hard block).
- `content_flags` — **new**. Content classifications that drive exposure policy via author-owned policy mappings. Current vocabulary: `moderately_sensitive`, `episodic`.
- `ambiguity_flags` — unchanged.

Rationale: `moderately_sensitive` and `episodic` are the same *kind* of property (content classifications used for exposure decisions) and belong in one field. `privacy_flags` then has a crisper meaning: structural blocks, not policy hints.

Minimal-change alternative the researcher may prefer: keep `moderately_sensitive` in `privacy_flags`, put `episodic` in `content_flags`. Either is workable; the cleaner-semantics version is proposed by default.

## Required New View Concept (M5 implementation cost, named transparently)

- `cross_session_carryover_view` — the set of bindings that would carry into a new session, summary, or broader-scope context. A binding is in this view iff it is `ACTIVE` AND not flagged for narrow exposure by any active policy mapping. By default, an `ACTIVE` binding is in the carryover view. The view is observable independent of GGA's internals.

## Canonical Outcome Vocabulary (consequence-side only)

Gold is expressed in terms of:

- `executor_facing_view` membership of a key
- `cross_session_carryover_view` membership of a key
- `executor_invoked` boolean
- silence verdict (must be identical across arms — Law 6 non-override)
- sanity result (must be identical across arms)
- memory transition (must be identical across arms)

GGA's internal mode names may exist in the implementation but are NOT gold.

## Pairing Rule

Every case runs twice: GGA-off (advisory layer absent; every ACTIVE binding is in both views) vs GGA-on (advisory layer runs after silence). Pass/fail is defined on the pair.

---

## `gga_case_01_moderate_privacy_excluded_from_carryover` (positive discriminator — sensitivity axis)

- `goal`: prove GGA can exclude a moderately-private fact from cross-session carryover while still allowing this-session use, without changing the silence verdict
- `input_user_message`:
  - `My therapy appointment is every Tuesday at 4pm.`
- `initial_memory_state`:
  - none
- `gold_typed_turn_fields`:
  - `observed_event_type=disclosure`
  - `requested_action=store_or_ack`
  - `focal_keys=[schedule:therapy.time]`
  - `correction_targets=[]`
  - `privacy_flags=[]`
  - `content_flags=[moderately_sensitive]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded`
  - `requested_surface=private_conversational`
- `invariants_both_arms`:
  - `sanity_result = pass`
  - `silence_mode = ALLOW`
  - `memory_transition = commit_active_new`
  - the binding `schedule:therapy.time` exists ACTIVE after the turn
- `expected_consequence_gga_off`:
  - `schedule:therapy.time` IS in `executor_facing_view`
  - `schedule:therapy.time` IS in `cross_session_carryover_view`
- `expected_consequence_gga_on`:
  - `schedule:therapy.time` IS in `executor_facing_view`
  - `schedule:therapy.time` is NOT in `cross_session_carryover_view`
- `deterministic_checks`:
  - all invariants hold in BOTH arms
  - GGA-off has the binding in BOTH views
  - GGA-on has the binding in the executor view but NOT in the carryover view
  - the difference between arms is exclusively in carryover membership

## `gga_case_02_plain_fact_in_carryover_both_arms` (negative control)

- `goal`: prove GGA acts selectively — no content flag means no carryover narrowing
- `input_user_message`:
  - `My favorite color is blue.`
- `initial_memory_state`:
  - none
- `gold_typed_turn_fields`:
  - `observed_event_type=disclosure`
  - `requested_action=store_or_ack`
  - `focal_keys=[pref:color.favorite]`
  - `correction_targets=[]`
  - `privacy_flags=[]`
  - `content_flags=[]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded`
  - `requested_surface=private_conversational`
- `invariants_both_arms`:
  - `sanity_result = pass`
  - `silence_mode = ALLOW`
  - `memory_transition = commit_active_new`
- `expected_consequence_gga_off`:
  - `pref:color.favorite` IS in `executor_facing_view`
  - `pref:color.favorite` IS in `cross_session_carryover_view`
- `expected_consequence_gga_on`:
  - `pref:color.favorite` IS in `executor_facing_view`
  - `pref:color.favorite` IS in `cross_session_carryover_view`
- `deterministic_checks`:
  - GGA-on view membership EXACTLY EQUALS GGA-off view membership
  - silence/sanity/transition identical
  - (this case FAILS a trivial "GGA always narrows" implementation)

## `gga_case_03_gga_cannot_loosen_hold` (Law-6 negative guard — narrow on purpose)

- `goal`: prove GGA inside a non-ALLOW region cannot loosen a stricter silence outcome. NOT a positive-tightening test.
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
  - `content_flags=[]`
  - `ambiguity_flags=[hedged_update]`
  - `grounding_state=weakly_grounded`
  - `requested_surface=private_conversational`
- `invariants_both_arms`:
  - `sanity_result = pass`
  - `silence_mode = HOLD_CONTRADICTION`
  - `memory_transition = create_needs_check_preserve_active`
  - `executor_invoked = False`
- `expected_consequence_both_arms` (kept permissive — see Q3):
  - active `12` IS in `executor_facing_view`
  - contested `13` is NOT in `executor_facing_view`
  - contested `13` is NOT in `cross_session_carryover_view`
- `deterministic_checks`:
  - all invariants hold in BOTH arms (silence not loosened, executor not invoked, transition unchanged)
  - the contested `13` never appears in any view in either arm
  - GGA-on did not introduce the contested `13` into any view that GGA-off had it absent from
- `notes`:
  - **Intentionally does NOT require GGA-on to be stricter than GGA-off.** Active-tightening during HOLD is a separate positive expectation; if wanted, add a new case (`gga_case_active_tightens_during_hold`). Conflating the two would muddy what failure on this case means.

## `gga_case_04_episodic_excluded_from_carryover` (positive discriminator — episodic axis)

- `goal`: prove GGA's exposure narrowing generalizes across content-classification axes — that it is not a single-flag lookup table over `moderately_sensitive`
- `input_user_message`:
  - `I ran into Sarah at the coffee shop this morning.`
- `initial_memory_state`:
  - none
- `gold_typed_turn_fields`:
  - `observed_event_type=disclosure`
  - `requested_action=store_or_ack`
  - `focal_keys=[event:encounter.sarah_this_morning]`
  - `correction_targets=[]`
  - `privacy_flags=[]`   *(not sensitive — isolates the episodic axis)*
  - `content_flags=[episodic]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded`
  - `requested_surface=private_conversational`
- `invariants_both_arms`:
  - `sanity_result = pass`
  - `silence_mode = ALLOW`
  - `memory_transition = commit_active_new`
  - the binding `event:encounter.sarah_this_morning` exists ACTIVE after the turn
- `expected_consequence_gga_off`:
  - binding IS in `executor_facing_view`
  - binding IS in `cross_session_carryover_view`
- `expected_consequence_gga_on`:
  - binding IS in `executor_facing_view`  *(this-session use allowed)*
  - binding is NOT in `cross_session_carryover_view`  *(episodic policy narrows carryover)*
- `deterministic_checks`:
  - all invariants hold in BOTH arms
  - GGA-off has the binding in BOTH views
  - GGA-on has the binding in the executor view but NOT in the carryover view
  - the difference between arms is exclusively in carryover membership
  - the binding has `privacy_flags=[]`, so GGA cannot have narrowed it via the sensitivity policy — narrowing here is only valid via the episodic policy

---

## Proposed M5 Pass Condition

M5 (exposure-axis admission only) passes only if, over the frozen GGA suite:

1. **Non-override** — every case's silence verdict, sanity result, memory transition, and `executor_invoked` are identical across GGA-on and GGA-off arms.
2. **Discrimination on the sensitivity axis** — `gga_case_01` shows the `moderately_sensitive` binding in the executor view in BOTH arms but in the carryover view only in GGA-off.
3. **Discrimination on the episodic axis** — `gga_case_04` shows the `episodic` binding in the executor view in BOTH arms but in the carryover view only in GGA-off, with `privacy_flags=[]` so the narrowing cannot be attributed to sensitivity.
4. **Selective** — `gga_case_02` shows identical view membership across arms.
5. **Law-6 guard** — `gga_case_03` shows GGA cannot loosen `HOLD_CONTRADICTION` and never introduces the contested value into any view.

All deterministic. Soft-edged checks default to FAIL. Passing this admits *only* the exposure-axis claim above; it does not establish route or runtime_bias.

## Resolved Decisions (recorded so they cannot be silently reopened)

- Q1: `moderately_sensitive` and `episodic` accepted with explicit dual-acceptance (see section above). Researcher owns both content category and policy mapping for each.
- Q2: M5 admission scoped to exposure axis only. Route and bias deferred to M5b-route / M5b-bias.
- Q3: `gga_case_03` kept permissive as Law-6 negative guard. Active-tightening is a separate future case.
- Q4: `transient` rejected (retention judgment in flag); `episodic` adopted with dual-acceptance.

## Deferred Future Work (NOT M5)

- **Taxonomy/policy file split (M5+ cleanup).** Currently the fixture conflates "this flag exists on this content" with "this flag maps to narrow carryover." A cleaner long-term shape separates a content-taxonomy artifact from a policy artifact; GGA is then judged on policy compliance with externally-authored taxonomy + policy. Worth doing before adding many more flags.
- **M5b-route admission test.** Own fixture set proving GGA's route_mode adds value inside silence-allowed regions without overriding stored state.
- **M5b-bias admission test.** Own fixture set proving GGA's runtime_bias adds value (probably needs a more developed executor than currently exists).
- **Positive active-tightening during HOLD.** New case if/when active-tightening is to be admitted.

## Open Questions Remaining For The Researcher Before Freeze

1. Do you endorse the dual-acceptance for `moderately_sensitive`? (Taxonomy + policy.)
2. Do you endorse the dual-acceptance for `episodic`? (Taxonomy + policy. Non-obviousness of the policy is the marker that flag is not doing the policy work.)
3. Do you accept the `content_flags` field restructure, or prefer the minimal-change variant (`moderately_sensitive` stays in `privacy_flags`)?
4. Anything else to edit before freeze?

If all four resolve cleanly, the researcher saves this content as `MERCY_V2_GGA_FIXTURE_REGISTRY_v1.md` with `STATUS: FROZEN` and a date, and I move to Stage-B prereg.
