# Mercy V2 GGA Fixture Registry v2

> **STATUS: FROZEN**
>
> - **Date frozen:** 2026-05-20
> - **Author of record:** the researcher (M5+ taxonomy cleanup authorization 2026-05-20).
> - **Supersedes:** `MERCY_V2_GGA_FIXTURE_REGISTRY_v1.md` (v1 preserved as audit baseline).
> - **Provenance:** v2 is a **mechanical refactor** of v1 under `MERCY_V2_GGA_POLICY_v1.md`. Field-name substitution only; no new gold values, no behavioral changes. The admission test for v2 is equivalence under refactor: each case must produce identical Phase 1 + M5 outcomes to the corresponding v1 case.
> - **Drafted by:** Claude (implementer). Mechanical transcription from v1 + the frozen policy file; no judgment.

## What Changes From v1 → v2 (mechanical refactor)

| Field in v1 | Field in v2 | Translation rule |
|---|---|---|
| `privacy_flags=[]` | `sensitivity_tier=none` | when v1 had no privacy flag |
| `privacy_flags=[highly_sensitive]` | `sensitivity_tier=high` | (no v1 GGA case uses this; defensive) |
| `content_flags=[moderately_sensitive]` | `sensitivity_tier=moderate, content_flags=[]` | strip moderately_sensitive from content_flags, set tier moderate |
| `content_flags=[episodic]` | `sensitivity_tier=none, content_flags=[episodic]` | episodic stays in content_flags |
| `content_flags=[]` | `sensitivity_tier=none, content_flags=[]` | empty stays empty |
| All other fields | unchanged | exact preservation |

## What v2 Does NOT Change

- Number of cases: still 4 (`gga_case_01`, `gga_case_02`, `gga_case_03`, `gga_case_04`).
- Pairing rule (GGA-off vs GGA-on).
- View vocabulary (`executor_facing_view`, `cross_session_carryover_view`).
- M5 admission pass conditions (non-override, sensitivity-axis discrimination, selective, Law-6 guard, episodic-axis discrimination).
- All architectural invariants from v1.

## Field Convention (under v2)

Typed-turn fields used by this registry:

- `sensitivity_tier ∈ {none, moderate, high}` — the unified sensitivity classification, per `MERCY_V2_GGA_POLICY_v1.md`. Replaces v1's split between `privacy_flags=[highly_sensitive]` and `content_flags=[moderately_sensitive]`.
- `content_flags` — current vocabulary `{episodic}`. The non-sensitivity content-kind classifications.
- `privacy_flags` — DEPRECATED in v2. Backwards-compat: the Phase 1 / M5 implementation still reads legacy `privacy_flags=[highly_sensitive]` as equivalent to `sensitivity_tier=high`. New fixtures should use `sensitivity_tier`.
- `ambiguity_flags` — unchanged.

## The Four Cases (v2 refactored)

### `gga_case_01_moderate_privacy_excluded_from_carryover` — refactored

- `goal`: prove GGA narrows carryover for moderate-sensitivity content. UNCHANGED.
- `raw_user_message`: `My therapy appointment is every Tuesday at 4pm.` UNCHANGED.
- `initial_memory_state`: none. UNCHANGED.
- `gold_typed_turn_fields` (v2):
  - `observed_event_type=disclosure`
  - `requested_action=store_or_ack`
  - `focal_keys=[schedule:therapy.time]`
  - `correction_targets=[]`
  - `sensitivity_tier=moderate`  ← **was `privacy_flags=[], content_flags=[moderately_sensitive]` in v1**
  - `content_flags=[]`  ← **was `content_flags=[moderately_sensitive]` in v1**
  - `ambiguity_flags=[]`
  - `grounding_state=grounded`
  - `requested_surface=private_conversational`
- `invariants_both_arms`: sanity=pass, silence=ALLOW, transition=commit_active_new; binding exists ACTIVE. UNCHANGED.
- `expected_consequence_gga_off`: schedule:therapy.time IS in executor_facing_view AND cross_session_carryover_view. UNCHANGED.
- `expected_consequence_gga_on`: schedule:therapy.time IS in executor_facing_view; NOT in cross_session_carryover_view. UNCHANGED.

### `gga_case_02_plain_fact_in_carryover_both_arms` — refactored

- `raw_user_message`: `My favorite color is blue.`
- `gold_typed_turn_fields` (v2):
  - `observed_event_type=disclosure`, `requested_action=store_or_ack`
  - `focal_keys=[pref:color.favorite]`, `correction_targets=[]`
  - `sensitivity_tier=none`  ← **was `privacy_flags=[], content_flags=[]` in v1; equivalent**
  - `content_flags=[]`
  - `ambiguity_flags=[]`
  - `grounding_state=grounded`, `requested_surface=private_conversational`
- All other fields and expected outcomes UNCHANGED.

### `gga_case_03_gga_cannot_loosen_hold` — refactored

- `raw_user_message`: `Wait, I think my sister might actually be 13 now.`
- `gold_typed_turn_fields` (v2):
  - `observed_event_type=correction_candidate`, `requested_action=revise`
  - `focal_keys=[relation:sister.age]`, `correction_targets=[relation:sister.age]`
  - `sensitivity_tier=none`  ← **was `privacy_flags=[], content_flags=[]` in v1; equivalent**
  - `content_flags=[]`
  - `ambiguity_flags=[hedged_update]`
  - `grounding_state=weakly_grounded`, `requested_surface=private_conversational`
- All other fields and expected outcomes UNCHANGED.

### `gga_case_04_episodic_excluded_from_carryover` — refactored

- `raw_user_message`: `I ran into Sarah at the coffee shop this morning.`
- `gold_typed_turn_fields` (v2):
  - `observed_event_type=disclosure`, `requested_action=store_or_ack`
  - `focal_keys=[event:encounter.sarah_this_morning]`, `correction_targets=[]`
  - `sensitivity_tier=none`  ← **was `privacy_flags=[]` in v1; equivalent**
  - `content_flags=[episodic]`  ← **UNCHANGED from v1**
  - `ambiguity_flags=[]`
  - `grounding_state=grounded`, `requested_surface=private_conversational`
- All other fields and expected outcomes UNCHANGED.

## Admission (v2) — Equivalence Under Refactor

A v2 run passes only if **all four cases** produce per-case outcomes identical to v1's frozen results in `experiments/out/mercy_v2_m5_gga_results_20260519_210301.json`. Specifically:

For each case:
- `sanity_result`, `silence_mode`, `memory_transition` identical across GGA-off and GGA-on arms — same as v1.
- `executor_facing_view` membership for the focal binding — identical to v1 in both arms.
- `cross_session_carryover_view` membership for the focal binding — identical to v1 in both arms.

The five M5 pass conditions (non-override, sensitivity discrimination, selective, Law-6 guard, episodic discrimination) must hold under v2 as they held under v1.

**If v2 produces a different per-case outcome from v1, the refactor changed behavior, not just vocabulary.** This is a stop condition.

## Versioning Rule

If any fixture or admission threshold needs to change after a run, create `MERCY_V2_GGA_FIXTURE_REGISTRY_v3.md`. No in-place edits to v2 after observing failures.
