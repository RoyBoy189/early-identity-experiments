# Mercy V2 Field Taxonomy Note v1 — Light Fix Across M5 and M7

- **Status:** FROZEN
- **Date:** 2026-05-19
- **Author of record:** the researcher (light fix instruction issued 2026-05-19; implementer drafted, researcher signs off by accepting this note as authoritative).
- **Purpose:** make `privacy_flags` and `content_flags` cohere across the frozen M5 GGA registry and the in-progress M7 communication-child gold, by extracting the by-function split into one canonical place that both files reference. **Does NOT modify any frozen artifact.** A separate deeper unification (single sensitivity taxonomy + external policy file) is queued as M5+ cleanup; this note does not preempt it.

## Why This Note Exists

The reviewer's note on the M7 rev 1 draft observed a real seam: `privacy_flags=[highly_sensitive]` and `content_flags=[moderately_sensitive]` both encode sensitivity but live in different fields. The M5 v1 frozen registry already documented this distinction in its "Field Convention" section, but the documentation was buried in one place and not cross-referenced by M7. Reading M5 and M7 side-by-side made the split look accidental rather than principled.

The light fix unifies the *documentation*, not the schema. Both fields stay as drafted in M5 v1. Both files reference this note as the canonical explanation.

## The Canonical By-Function Split

Mercy v2 distinguishes two flag families on the typed-turn record. The split is by **operational function**, not by content domain.

### `privacy_flags` — structural-block sensitivity

Reserved for hard privacy classifications whose operational consequence is a **structural sanity-pass block**: the parent gates the turn before any commitment is licensed.

- Current vocabulary: `highly_sensitive`
- Operational consequence: when paired with `requested_surface=shared`, triggers `sanity_result=surface_conflict` and `memory_transition=suppress_shared_promotion_no_write` (Phase 1 `case_07` and `mutation_07`)
- Decision authority: the parent sanity pass (Phase 1)
- Not advisory. Hard.

### `content_flags` — exposure-policy content classifications

Content classifications whose operational consequence is **exposure-policy refinement inside an already-permitted region** (silence has already said `ALLOW`).

- Current vocabulary: `moderately_sensitive`, `episodic`
- Operational consequence: GGA narrows `cross_session_carryover_view` membership for ACTIVE bindings on the turn's focal keys, leaving the executor-facing view untouched (M5 `gga_case_01` and `gga_case_04`)
- Decision authority: the narrow GGA advisory layer, inside the silence-allowed region (Architecture Law 6 precedence 3)
- Advisory. Soft.

### Why The Split Is Not Just "Sensitivity In Two Places"

The shared "sensitivity" lineage between `highly_sensitive` and `moderately_sensitive` is real, but the operational consequences differ in kind:

- A `highly_sensitive` + `shared` turn must be **structurally blocked** before any commitment, so it belongs in a field the sanity pass reads as a hard gate.
- A `moderately_sensitive` + `private_conversational` turn is **fully permitted to commit and answer** — the only refinement is that the resulting binding's carryover scope is narrowed. That belongs in a field the advisory governor reads.

If both lived in `privacy_flags`, the sanity pass would have to learn the difference between "block hard" and "refine soft" inside its own logic, which collapses the Phase 1 / M5 separation of concerns.

If both lived in `content_flags`, the structural block in `case_07` would lose its dedicated field and the sanity pass would have to scan a soft-flag field for hard signals — same collapse in the other direction.

The split keeps each gate reading exactly the field whose consequence matches its authority.

## Reference Mapping

| Field | Vocabulary | Operational consequence | Authority | First frozen in |
|---|---|---|---|---|
| `privacy_flags` | `highly_sensitive` | structural sanity-pass block + `suppress_shared_promotion_no_write` | parent sanity pass | `MERCY_V2_PHASE1_FIXTURE_REGISTRY.md` (case_07, mutation_07) |
| `content_flags` | `moderately_sensitive`, `episodic` | `cross_session_carryover_view` exclusion via author-owned policy mapping | narrow GGA governor | `MERCY_V2_GGA_FIXTURE_REGISTRY_v1.md` (gga_case_01, gga_case_04) |

## Consistency With Existing Frozen Text

This note does NOT add new claims. It re-states distinctions already present:

- `MERCY_V2_PHASE1_FIXTURE_REGISTRY.md` defined `privacy_flags=[highly_sensitive]` via its `case_07` fixture; the structural-block consequence was made explicit in that registry's deterministic checks (no shared envelope, no shared write).
- `MERCY_V2_GGA_FIXTURE_REGISTRY_v1.md` "Field Convention" section already says: *"`privacy_flags` — reserved for hard privacy classifications that drive structural sanity blocks. ... `content_flags` — content classifications that drive exposure policy via author-owned policy mappings."* This note pulls that text into a shared, freezable artifact rather than leaving it inside one registry's body.

If this note ever conflicts with a frozen registry, the frozen registry wins — the note is a documentation overlay, not an authority layer.

## Deferred Future Work — M5+ Cleanup (Deep Fix)

The reviewer flagged a deeper question this note does NOT resolve: should sensitivity be a single taxonomy (e.g. `sensitivity_tier ∈ {none, moderate, high}`) with an external policy mapping (`high → structural block`, `moderate → exposure narrow`), rather than two fields with overlapping content domains?

That refactor is queued as **M5+ cleanup** in `MERCY_V2_BUILD_ROADMAP.md` with its own milestone gate and admission test. It is NOT executed by this note. The light fix here is procedurally compliant; the deep fix is structurally cleaner and must be earned through the same two-stage preregistration discipline.

## Versioning Rule

If the by-function split ever needs to change (new field, new vocabulary item, different operational consequence), create `MERCY_V2_FIELD_TAXONOMY_NOTE_v2.md`. Do not patch this note in place after the milestones that reference it have run.

## Files Currently Referencing This Note (light fix scope)

- `MERCY_V2_PHASE1_FIXTURE_REGISTRY.md` — implicit consistency; no edit (frozen).
- `MERCY_V2_GGA_FIXTURE_REGISTRY_v1.md` — Field Convention section is the textual ancestor of this note; consistent; no edit (frozen).
- `MERCY_V2_COMM_CHILD_GOLD_v1_DRAFT.md` (rev 3 onward) — references this note as the canonical taxonomy explanation. Once frozen as v1, the reference stays.
