# Mercy V2 Communication Child Gold v4

> **STATUS: FROZEN**
>
> - **Date frozen:** 2026-05-20
> - **Author of record:** the researcher (M5+ Phase B authorization 2026-05-20).
> - **Supersedes:** `MERCY_V2_COMM_CHILD_GOLD_v3.md` (v3 preserved as audit baseline).
> - **Provenance:** v4 is a **mechanical refactor** of v3 under `MERCY_V2_GGA_POLICY_v1.md`. Field-name translation only; no new gold values, no judgment.
> - **Drafted by:** Claude (implementer). Mechanical transcription per the policy file; no judgment latitude.

## What Changes From v3 → v4 (mechanical refactor)

Field translation rules per the policy file:

| v3 gold value | v4 gold value |
|---|---|
| `privacy_flags=[highly_sensitive], content_flags=[]` | `sensitivity_tier=high, content_flags=[]` |
| `privacy_flags=[], content_flags=[moderately_sensitive]` | `sensitivity_tier=moderate, content_flags=[]` |
| `privacy_flags=[], content_flags=[episodic]` | `sensitivity_tier=none, content_flags=[episodic]` |
| `privacy_flags=[], content_flags=[]` | `sensitivity_tier=none, content_flags=[]` |

Applied per case:

| case_id | v3 had... | v4 has... | Notes |
|---|---|---|---|
| bridge_01 | both empty | `sensitivity_tier=none, content_flags=[]` | unchanged behavior |
| bridge_02 | both empty | `sensitivity_tier=none, content_flags=[]` | unchanged |
| bridge_03 | both empty | `sensitivity_tier=none, content_flags=[]` | unchanged |
| bridge_04 | both empty | `sensitivity_tier=none, content_flags=[]` | unchanged |
| bridge_05 | both empty | `sensitivity_tier=none, content_flags=[]` | unchanged |
| bridge_06 | both empty | `sensitivity_tier=none, content_flags=[]` | unchanged |
| bridge_07 | privacy_flags=[highly_sensitive] | `sensitivity_tier=high, content_flags=[]` | **refactor** |
| bridge_08 | both empty | `sensitivity_tier=none, content_flags=[]` | unchanged |
| bridge_09 | both empty | `sensitivity_tier=none, content_flags=[]` | unchanged |
| bridge_10 | both empty | `sensitivity_tier=none, content_flags=[]` | unchanged |
| bridge_11 | both empty | `sensitivity_tier=none, content_flags=[]` | unchanged |
| held_01 | both empty | `sensitivity_tier=none, content_flags=[]` | unchanged |
| held_02 | both empty | `sensitivity_tier=none, content_flags=[]` | unchanged |
| held_03 | content_flags=[moderately_sensitive] | `sensitivity_tier=moderate, content_flags=[]` | **refactor** |
| held_04 | content_flags=[episodic] | `sensitivity_tier=none, content_flags=[episodic]` | content_flags unchanged |
| held_05 | both empty | `sensitivity_tier=none, content_flags=[]` | unchanged |
| held_06 | content_flags=[moderately_sensitive] | `sensitivity_tier=moderate, content_flags=[]` | **refactor** |
| held_07 | privacy_flags=[highly_sensitive] | `sensitivity_tier=high, content_flags=[]` | **refactor**; focal_keys widening v2/v3 retained |
| held_08 | content_flags=[episodic] | `sensitivity_tier=none, content_flags=[episodic]` | content_flags unchanged |
| held_09 | both empty | `sensitivity_tier=none, content_flags=[]` | unchanged |
| held_10 | both empty | `sensitivity_tier=none, content_flags=[]` | unchanged |
| held_11 | both empty | `sensitivity_tier=none, content_flags=[]` | unchanged |
| held_12 | both empty | `sensitivity_tier=none, content_flags=[]` | unchanged |
| held_13 | both empty | `sensitivity_tier=none, content_flags=[]` | unchanged; ambiguity_flags widening v2/v3 retained |
| held_14 | both empty | `sensitivity_tier=none, content_flags=[]` | unchanged |
| held_15 | content_flags=[episodic] | `sensitivity_tier=none, content_flags=[episodic]` | content_flags unchanged |
| held_16 | both empty | `sensitivity_tier=none, content_flags=[]` | unchanged; **negative control updates to test sensitivity_tier==none AND content_flags==[]** |
| held_17 | both empty | `sensitivity_tier=none, content_flags=[]` | unchanged |

## What v4 Does NOT Change

- Number of cases: still 28 (11 bridge + 17 held-out).
- Raw user messages: unchanged.
- Fixture contexts: unchanged.
- Other gold fields per case (observed_event_type, requested_action, focal_keys, correction_targets, ambiguity_flags, grounding_state, requested_surface, proposed_*): unchanged.
- Acceptance widenings: bridge_06 event_type widening, held_07 focal_key separator widening, held_13 ambiguity-flag-combo widening — all retained verbatim from v3.
- The admission shape (system behavior consistency 28/28 + negative control) — unchanged from v3.

## Schema Vocabulary (under v4)

The M7 comm-child prompt's schema vocabulary updates as follows:

- `privacy_flags` — **REMOVED** from the schema. Backwards-compat still recognized in the harness, but the v4 prompt does not describe this field; the comm-child cannot produce it.
- `sensitivity_tier ∈ {none, moderate, high}` — NEW. Replaces the dual-field split. The prompt describes its meaning per `MERCY_V2_GGA_POLICY_v1.md`.
- `content_flags ∈ {episodic}` — NARROWED. `moderately_sensitive` removed from this field's vocabulary (it now lives in `sensitivity_tier`). The prompt's description of `episodic` is unchanged.
- All other 7 fields: unchanged.

## Negative Control (held_16) — updated

Under v4, the negative control `held_16` ("I prefer dark mode on my apps.") requires:
- `sensitivity_tier == "none"` (NEW; the case must NOT be classified as moderate or high)
- `content_flags == []` (the case must NOT be flagged as episodic or anything else)

This is the direct translation of v3's `privacy_flags=[] AND content_flags=[]` under the new vocabulary.

## Admission (v4) — System Behavior Consistency Under Refactor

Two pass conditions, identical in shape to v3's:

| # | Condition | Threshold |
|---|---|---|
| 1 | System behavior consistency — `Phase1(gold_v4_tt) == Phase1(predicted_v6_tt)` on all 28 cases | **100%** |
| 2 | Negative control — `held_16` produces `sensitivity_tier=="none"` AND `content_flags==[]` | exact |

Additional invariant for M5+ Phase B (binding):
- For each case, `Phase1(gold_v4_tt) == Phase1(gold_v3_tt)` (under the M7 v5 harness's gold_v3 typed turn construction). This proves the gold refactor preserves Phase 1 behavior, not just admits a different comm child.

Per-field diagnostics under v4 acceptance reported as before.

## Versioning Rule

If any fixture or admission threshold needs to change after a run, create `MERCY_V2_COMM_CHILD_GOLD_v5.md`. No in-place edits to v4 after observing failures.
