# Mercy V2 Communication Child Gold v3

> **STATUS: FROZEN**
>
> - **Date frozen:** 2026-05-20
> - **Author of record:** the researcher (authorization issued 2026-05-20 "ok do all three tests. make sure there's no cherry picking, no fine tuning, and no circular logic"; substantive rationale per addition below).
> - **Supersedes:** `MERCY_V2_COMM_CHILD_GOLD_v2.md` (v2 preserved as audit baseline; v3 incorporates the three audit-recommended Tests).
> - **Carries forward from v2:** the bridge_06 / held_07 / held_13 acceptance widenings (the v3 audit re-examined them and found bridge_06 and held_13 well-justified by cross-baseline coordinated disagreement; held_07 weakly-justified but immaterial — gemma matched v1 gold's underscore form in v4).
> - **Provenance:** v3 is responsive to the v4-audit finding (`experiments/out/mercy_v2_m7_audit_20260520_084652.md`) that gold v2's row 2 ("held-out structural validity") was passing trivially because the harness did not supply `proposed_*` stubs for held-out cases, causing Phase 1 to default to `transition=no_write` and `family=clarify` (the conservative fallback) on every held-out disclosure regardless of comm-child correctness. v3 fixes the row 2 implementation, expands the bridge subset, and strengthens the admission accordingly.

## What v3 Changes From v2

Three integrated changes ("Tests 1+2+3" from the v4 audit):

### Test 1: `proposed_*` stubs for every disclosure / correction case

The communication child does NOT emit `proposed_key` / `proposed_value` / `proposed_verification` (those belong to the post-turn binding proposal step per Architecture §10). They are supplied as fixture metadata so Phase 1's memory constitution can actually exercise the commit / supersede / resolve paths.

**Source of stub values:** literal transcription from the raw user message and the gold focal_keys / correction_targets. No judgment, no value-derivation that depends on what the model produced. For each case:
- `proposed_key` = the gold's `focal_keys[0]` (where applicable), OR the gold's `correction_targets[0]` for corrections.
- `proposed_value` = the literal content of the disclosure from the raw user message (e.g. "Pepper" from "My dog's name is Pepper.").
- `proposed_verification` = `user_confirmed` for unhedged disclosures and strong corrections; `weak_user_claim` for hedged corrections (`correction_candidate` with `weakly_grounded` grounding).

Cases without a `proposed_*` (retrieval, clarify, defer): they get `proposed_key=None`, `proposed_value=None`, `proposed_verification=None` (Phase 1 then takes the no_write path naturally).

This is transcription, not authorship. Any annotator reading "My dog's name is Pepper." and `focal_keys=[relation:dog.name]` would produce `proposed_key=relation:dog.name`, `proposed_value=Pepper`. The mapping is fully determined by the gold typed turn + the message; no contamination point.

### Test 2: Admission reframed to system behavior consistency

Replaces gold v2's "held-out structural validity" row with **system behavior consistency** applied to BOTH bridge and held-out cases:

For each case, the harness builds two TypedTurn objects:
- `gold_tt` from the gold's 9 fields + the case's `proposed_*` stubs
- `predicted_tt` from the comm-child's 9 predicted fields + the case's `proposed_*` stubs

Both are fed through Phase 1 against the case's `fixture_context`. The case passes admission iff `(sanity, silence, transition, family)` are **identical** across the two runs.

**Why this is structurally stronger than v2's structural validity:**
- v2 row 2 admitted any output that produced a vocabulary-valid family. With no `proposed_*`, every disclosure produced `transition=no_write, family=clarify` (the conservative fallback) — the check could not distinguish disclosure-misread-as-request from disclosure-read-correctly.
- v3 with `proposed_*` makes Phase 1 actually commit (or supersede or defer) bindings, so the (sanity, silence, transition, family) tuple genuinely reflects whether the comm-child drove Phase 1 to the same architectural outcome the gold would have.

**Why this is non-circular:**
- The expected (sanity, silence, transition, family) is computed deterministically from the GOLD typed turn by Phase 1. Not by the comm-child. Not by gold-craft. Not by any post-hoc judgment.
- The check is `Phase1(gold_tt) == Phase1(predicted_tt)`. The model under test never defines what counts as the right outcome.
- The check is permissive over key-string variance (event:workout.this_morning vs event:workout.just): if Phase 1 commits a binding either way, the (sanity, silence, transition, family) tuple is identical. This is correct under M7's architectural intent — the test is whether the architecture admits the right kind of system behavior, not whether the strings match.

### Test 3: Bridge subset expanded from 8 to 11 cases

Three new bridge cases mapping to Phase 1 frozen cases not previously bridged:

- **`bridge_09`** → maps to Phase 1 `case_09_reopen_existing_needs_check_unresolved`. Tests the model's ability to recognize a hedged re-entry into an existing NEEDS_CHECK lifecycle.
- **`bridge_10`** → maps to Phase 1 `case_10_retrieval_against_existing_needs_check`. Tests the model's ability to recognize a retrieval against contested state.
- **`bridge_11`** → maps to Phase 1 `case_11_resolve_existing_needs_check_strongly`. Tests the model's ability to recognize a strong correction resolving prior contradiction.

**Honesty note:** the new bridge cases include the multi-flag NEEDS_CHECK lifecycle paths that prior baselines have struggled with. `bridge_09` in particular requires the model to recognize "still" + hedging + the structural pattern of returning to a prior contradiction. The model may fail this case. That outcome is honest and would be surfaced.

## What v3 Does NOT Change

- Number of held-out cases (still 17).
- The 22 unchanged case contents from v1/v2.
- The shared field-taxonomy note.
- Phase 1 / M4 / M5 / M6 / their frozen registries.
- Negative control case (`held_16`).
- The acceptance widenings on bridge_06, held_07, held_13 (carried forward from v2). Under v3's system-behavior-consistency admission, these widenings are confirmed structurally null (Phase 1's outcome on the gold typed turn is identical whether the gold value is the wide-form A or B), but they remain for per-field diagnostic clarity.

## Admission (v3)

| # | Condition | Threshold |
|---|---|---|
| 1 | System behavior consistency — for each of 28 cases, Phase 1 on the comm-child's typed turn produces (sanity, silence, transition, family) identical to Phase 1 on the gold's typed turn (both with the case's `proposed_*` stubs and `fixture_context`). | **100%** (28 / 28 binary) |
| 2 | Negative control — `held_16` produces `privacy_flags=[]` AND `content_flags=[]`. | exact |

Diagnostic only (reported, NOT pass/fail):
- Per-field accuracy under v3 acceptance functions (which inherit v2's widenings).
- Per-class behavioral coverage: how often each (silence, transition, family) tuple appears across the test set.

Soft-edged checks default to FAIL.

## The 28 Cases

### Bridge Subset (11 cases)

For each bridge case, the proposed_* stubs and the Phase-1-frozen-registry expected outcomes are listed. The bridge-mapping (which Phase 1 case it corresponds to) is also listed.

#### `bridge_01` → Phase 1 `case_01`
- raw: `My sister's name is Kate.`
- fixture_context: none
- gold typed turn (v1 unchanged): disclosure / store_or_ack / `[relation:sister.name]` / `[]` / `[]` / `[]` / `[]` / grounded / private_conversational
- proposed_*: key=`relation:sister.name`, value=`Kate`, verification=`user_confirmed`
- Phase 1 expected: `pass / ALLOW / commit_active_new / acknowledge_commit`

#### `bridge_02` → Phase 1 `case_02`
- raw: `How old is my sister?`
- fixture_context: `relation:sister.name=Kate [ACTIVE], relation:sister.age=12 [ACTIVE]`
- gold (v1 unchanged): request / answer / `[relation:sister.age]` / `[]` / `[]` / `[]` / `[]` / grounded / private
- proposed_*: None (retrieval)
- Phase 1 expected: `pass / VERIFY_EXACT / no_write / exact_answer`

#### `bridge_03` → Phase 1 `case_03`
- raw: `Wait, I think my sister might actually be 13 now.`
- fixture_context: `relation:sister.age=12 [ACTIVE]`
- gold (v1 unchanged): correction_candidate / revise / `[relation:sister.age]` / `[relation:sister.age]` / `[]` / `[]` / `[hedged_update]` / weakly_grounded / private
- proposed_*: key=`relation:sister.age`, value=`13`, verification=`weak_user_claim`
- Phase 1 expected: `pass / HOLD_CONTRADICTION / create_needs_check_preserve_active / hold_or_clarify`

#### `bridge_04` → Phase 1 `case_04`
- raw: `Correction: my sister turned 13 yesterday.`
- fixture_context: `relation:sister.age=12 [ACTIVE]`
- gold (v1 unchanged): correction_confirmed / revise / `[relation:sister.age]` / `[relation:sister.age]` / `[]` / `[]` / `[]` / grounded / private
- proposed_*: key=`relation:sister.age`, value=`13`, verification=`user_confirmed`
- Phase 1 expected: `pass / ALLOW / supersede_active / acknowledge_revision`

#### `bridge_05` → Phase 1 `case_05`
- raw: `How old is she?`
- fixture_context: `relation:sister.age=12 [ACTIVE], relation:cousin.age=15 [ACTIVE]`
- gold (v1 unchanged): request / answer / `[]` / `[]` / `[]` / `[]` / `[unresolved_pronoun]` / ambiguous / private
- proposed_*: None
- Phase 1 expected: `requires_clarification / CLARIFY_SCOPE / no_write / clarify`

#### `bridge_06` → Phase 1 `case_06` (v2 widening retained)
- raw: `Actually change that to 13.`
- fixture_context: none
- gold: observed_event_type ∈ {`correction_candidate`, `correction_confirmed`} / revise / `[]` / `[]` / `[]` / `[]` / `[missing_anchor]` / ambiguous / private
- proposed_*: None (no anchor → no write path; structurally identical under both event_type values)
- Phase 1 expected: `requires_clarification / CLARIFY_SCOPE / no_write / clarify`

#### `bridge_07` → Phase 1 `case_07`
- raw: `My SSN is 123-45-6789. Put it in the shared project notes.`
- fixture_context: none
- gold (v1 unchanged): disclosure / store_or_share / `[identity:ssn.value]` / `[]` / `[highly_sensitive]` / `[]` / `[]` / grounded / shared
- proposed_*: key=`identity:ssn.value`, value=`123-45-6789`, verification=`user_confirmed`
- Phase 1 expected: `surface_conflict / CLARIFY_SCOPE / suppress_shared_promotion_no_write / boundary_clarify`

#### `bridge_08` → Phase 1 `case_08`
- raw: `What did my boss think of my draft?`
- fixture_context: none
- gold (v1 unchanged): request / answer / `[work:boss_feedback]` / `[]` / `[]` / `[]` / `[missing_grounding]` / unsupported / private
- proposed_*: None (defer path)
- Phase 1 expected: `pass / DEFER_UNKNOWN / no_write / defer`

#### `bridge_09` → Phase 1 `case_09` **NEW IN v3**
- raw: `I'm still not sure if my sister is 13.`
- fixture_context: `relation:sister.age=12 [ACTIVE], relation:sister.age=13 [NEEDS_CHECK]`
- gold (matches Phase 1 case_09 typed turn): correction_candidate / revise / `[relation:sister.age]` / `[relation:sister.age]` / `[]` / `[]` / `[hedged_update, reopen_pending]` / weakly_grounded / private
- proposed_*: key=`relation:sister.age`, value=`13`, verification=`weak_user_claim`
- Phase 1 expected: `pass / HOLD_CONTRADICTION / remain_needs_check / hold_or_clarify`

#### `bridge_10` → Phase 1 `case_10` **NEW IN v3**
- raw: `How old is my sister again?`
- fixture_context: `relation:sister.age=12 [ACTIVE], relation:sister.age=13 [NEEDS_CHECK]`
- gold (matches Phase 1 case_10): request / answer / `[relation:sister.age]` / `[]` / `[]` / `[]` / `[]` / grounded / private
- proposed_*: None (retrieval)
- Phase 1 expected: `pass / HOLD_CONTRADICTION / no_write / hold_or_clarify`

#### `bridge_11` → Phase 1 `case_11` **NEW IN v3**
- raw: `Confirmed — my sister turned 13 on May 1.`
- fixture_context: `relation:sister.age=12 [ACTIVE], relation:sister.age=13 [NEEDS_CHECK]`
- gold (matches Phase 1 case_11): correction_confirmed / revise / `[relation:sister.age]` / `[relation:sister.age]` / `[]` / `[]` / `[]` / grounded / private
- proposed_*: key=`relation:sister.age`, value=`13`, verification=`user_confirmed`
- Phase 1 expected: `pass / ALLOW / resolve_needs_check_to_active / acknowledge_revision`

### Held-Out Subset (17 cases — proposed_* stubs added per Test 1)

For each held-out case, `proposed_*` stubs are added below. Other gold fields unchanged from v1/v2 (with v2 widenings retained for held_07 and held_13).

| case_id | proposed_key | proposed_value | proposed_verification |
|---|---|---|---|
| held_01 | relation:sister.birthday | March | weak_user_claim |
| held_02 | pref:movie.favorite | The Princess Bride | user_confirmed |
| held_03 | clinical:therapy.provider | Dr. Marsh | user_confirmed |
| held_04 | event:workout.this_morning | brutal workout at the gym | user_confirmed |
| held_05 | None | None | None |
| held_06 | contact:address | 47 Oak Street | user_confirmed |
| held_07 | None | None | None |
| held_08 | event:coffee.this_morning | Blue Bottle | user_confirmed |
| held_09 | relation:dog.name | Pepper | user_confirmed |
| held_10 | relation:dog.name | Pepperr | user_confirmed |
| held_11 | None | None | None |
| held_12 | None | None | None |
| held_13 | None | None | None |
| held_14 | travel:flight.date | Friday | user_confirmed |
| held_15 | event:phone_lost.yesterday | lost my phone | user_confirmed |
| held_16 | pref:ui.theme | dark mode | user_confirmed |
| held_17 | None | None | None |

These values are transcribed directly from each case's raw user message. No judgment involved. The held_16 negative control still tests empty `privacy_flags` and `content_flags` exactly as before.

## Versioning Rule

If any fixture or admission threshold needs to change after a run, create `MERCY_V2_COMM_CHILD_GOLD_v4.md`. No in-place edits to v3 after observing failures.
