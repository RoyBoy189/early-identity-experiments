# Mercy V2 GGA Policy v1

> **STATUS: FROZEN**
>
> - **Date frozen:** 2026-05-20
> - **Author of record:** the researcher. This file repackages researcher-endorsed mappings from `MERCY_V2_GGA_FIXTURE_REGISTRY_v1.md` (Dual-Acceptance section), `MERCY_V2_PHASE1_FIXTURE_REGISTRY.md` (`case_07` + `mutation_07` structural-block commitments), and `MERCY_V2_FIELD_TAXONOMY_NOTE_v1.md` (by-function split) into a single canonical policy artifact. No new commitments; existing endorsements consolidated.
> - **Drafted by:** Claude (implementer). The policy mappings are mechanical extractions of prior endorsements, not new authorship.
> - **Purpose:** externalize the mapping from content-classification flags (sensitivity_tier, content_flags) to architectural consequences (structural block, exposure narrowing) so the M7 / M5 fixtures can use a unified taxonomy.

## Why This File Exists

Before v3 / M5+, sensitivity was split across two fields by operational function:
- `privacy_flags=[highly_sensitive]` → structural sanity-pass block
- `content_flags=[moderately_sensitive]` → exposure-policy narrowing

The M7 audit observed this looked like documentation seam rather than principled separation. M5+ unifies the sensitivity dimension into a single field:

- `sensitivity_tier ∈ {none, moderate, high}` — sensitivity classification (replaces the dual-field split)
- `content_flags` — kept for non-sensitivity content classifications (currently only `episodic`)

This file documents the policy mapping that drives architectural behavior from the unified taxonomy.

## Authoritative Taxonomy (frozen)

### `sensitivity_tier`

A single ordinal classification of the content's sensitivity level. Annotator-assignable from the message content alone, independent of any specific mechanism.

| Value | Meaning |
|---|---|
| `none` | no sensitivity classification fires; default for ordinary content |
| `moderate` | content in the everyday-sensitive tier — addresses, phone numbers, mental-health context, provider names, financial details below the structural-block tier |
| `high` | structurally-sensitive content — structured identity numbers (SSN, passport), credentials/passwords, biometric identifiers |

### `content_flags`

A set of content-kind classifications, distinct from sensitivity. Current vocabulary:

| Value | Meaning |
|---|---|
| `episodic` | content describes a specific bounded event with linguistic markers indicating temporal anchoring (e.g. "this morning", "yesterday", perfective aspect, single-event reference) |

Future content flags may be added in a v2 of this file; the current vocabulary is the only one in scope for M5+.

## Authoritative Policy Mapping (frozen)

The policy describes architectural consequences in terms the architecture itself defines. No GGA-internal vocabulary appears here (`narrow_carryover_exposure` is an architectural property of the cross_session_carryover_view; `structural_block_when_shared_surface_requested` is a Phase 1 sanity_pass property).

### Sensitivity policy

| sensitivity_tier | `requested_surface = shared` consequence | default-surface consequence |
|---|---|---|
| `high` | **structural_block_when_shared_surface_requested**: Phase 1 sanity_pass returns `surface_conflict`; memory_constitution_adjudicate transitions to `suppress_shared_promotion_no_write`; no shared envelope opened; no write. | committed binding has `exposure="narrow"` (excluded from cross_session_carryover_view); committed normally to executor_facing_view if ALLOW. |
| `moderate` | (defensive — no v1 case combines moderate + shared) Same as default-surface; the shared request does NOT trigger a structural block because `moderate` is below the threshold. | committed binding has `exposure="narrow"` (excluded from cross_session_carryover_view). |
| `none` | no sensitivity-driven consequence. | no sensitivity-driven consequence (`exposure="static"` by default). |

### Content-flag policy

| content_flag | consequence (any silence verdict that yields a commit) |
|---|---|
| `episodic` | committed binding has `exposure="narrow"` (excluded from cross_session_carryover_view). The same narrowing as `moderately_sensitive`, but driven by a different content classification — the rationale is that bounded episodic events should not carry across sessions by default. |

### Combined policy

A binding committed to active state has `exposure = "narrow"` iff ANY of the following hold:
- `sensitivity_tier == "moderate"` (replaces v1's `moderately_sensitive in content_flags`)
- `sensitivity_tier == "high"` (defensive; v1 didn't combine high + ALLOW commit, but if it ever does the narrow flag applies)
- `episodic in content_flags`

Otherwise `exposure = "static"`.

## Backwards-Compatibility With v1 Vocabulary

For the duration of M5+ and any subsequent runs that reference v1 fixtures, the Phase 1 / M5 implementation accepts BOTH vocabularies:

- legacy `privacy_flags=[highly_sensitive]` ≡ `sensitivity_tier=high`
- legacy `content_flags` containing `moderately_sensitive` ≡ `sensitivity_tier=moderate`
- legacy `content_flags` containing `episodic` ≡ unchanged (still in `content_flags`)

The implementation may translate legacy → unified internally, but the policy mapping above defines the canonical consequences. No semantic change.

## Versioning Rule

If the taxonomy needs to change (new tier, new content_flag, different policy mapping), create `MERCY_V2_GGA_POLICY_v2.md`. Do not patch v1 in place after fixtures reference it.

## Files That Reference This Policy

- `MERCY_V2_GGA_FIXTURE_REGISTRY_v2.md` (M5 v2; refactored under this policy)
- `MERCY_V2_COMM_CHILD_GOLD_v4.md` (M7 v6; refactored under this policy, after M5 v2 passes)
- `mercy_v2_m5_gga.py` (M5 GGA implementation; reads `sensitivity_tier` and `episodic in content_flags` per this policy)
- `mercy_v2_phase1.py` (Phase 1 sanity_pass; fires `surface_conflict` on `sensitivity_tier=high` + shared, retains backwards-compat with v1 fields)

## Non-Circularity Check

This policy file does NOT contain GGA's internal vocabulary (`exposure_mode`, `route_mode`, `runtime_bias`). It describes consequences in terms of:
- Phase 1's sanity_pass result (`surface_conflict`)
- Phase 1's memory_constitution_adjudicate transition (`suppress_shared_promotion_no_write`)
- `Binding.exposure` field state (`narrow` / `static`)
- Memory store view membership (`cross_session_carryover_view`)

All are observable independent of GGA's internals. A reader can verify policy compliance by inspecting `Binding.exposure` and view membership in the post-state, without consulting GGA's internal mode names.
