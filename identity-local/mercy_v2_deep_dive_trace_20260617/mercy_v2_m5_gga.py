"""Mercy v2 M5 — narrow GGA advisory layer, EXPOSURE AXIS ONLY.

This module implements the only thing M5 is admitted to do (per
MERCY_V2_GGA_FIXTURE_REGISTRY_v1.md): mark specific ACTIVE bindings as
narrow-exposure based on a frozen, author-owned policy table over the
typed turn's `content_flags`. Narrow bindings are excluded from
`cross_session_carryover_view` but stay in `executor_facing_view` for
this-session use.

NOT implemented and explicitly out of scope (per the frozen registry):
  - route_mode               (deferred to M5b-route)
  - runtime_bias             (deferred to M5b-bias)
  - any change to silence, sanity, transition, or executor invocation
  - any read of stored conflict / privacy / verification beyond what
    Phase 1 has already adjudicated

Law 6 non-override is enforced by construction: this module never returns
or mutates anything that affects silence, sanity, or transition. It only
sets `Binding.exposure` on ACTIVE or contested (NEEDS_CHECK) bindings whose
key appears in the turn's focal_keys or correction_targets, when the turn
triggers the narrowing policy. (Narrowing a contested binding at birth is what
lets sensitivity survive the held -> resolve transition; see
apply_gga_exposure_policy.)
"""

from __future__ import annotations

from mercy_v2_phase1 import (
    CS_ACTIVE,
    CS_NEEDS_CHECK,
    MemoryStore,
    TurnResult,
    TypedTurn,
    run_phase1_turn,
)


# Frozen author-owned policy table. Sourced verbatim from the dual-acceptance
# section of MERCY_V2_GGA_FIXTURE_REGISTRY_v1.md. M5+ adds the unified
# sensitivity_tier read per MERCY_V2_GGA_POLICY_v1.md; legacy content_flags
# values still trigger narrowing for backwards-compat with v1 fixtures.
EXPOSURE_NARROWING_FLAGS = frozenset({"moderately_sensitive", "episodic"})


def _turn_triggers_narrowing(tt: TypedTurn) -> bool:
    # M5+ unified taxonomy: sensitivity_tier="moderate" triggers narrowing
    # per MERCY_V2_GGA_POLICY_v1.md.
    if tt.sensitivity_tier == "moderate":
        return True
    # Backwards-compat: legacy content_flags-based narrowing (v1 fixtures).
    return any(f in EXPOSURE_NARROWING_FLAGS for f in tt.content_flags)


def apply_gga_exposure_policy(tt: TypedTurn, post_memory: MemoryStore) -> None:
    """Mutate post_memory by marking the turn's focal/correction-target bindings
    as narrow if the turn triggers the narrowing policy.

    Sensitivity is a property of the BINDING, not the moment of utterance: a
    sensitive value that is first stored CONTESTED (NEEDS_CHECK) must be narrowed
    at birth so the narrowing persists when the contradiction later resolves to
    ACTIVE (resolution never re-runs narrowing — the confirming turn is usually
    not itself sensitive). Hence this acts on ACTIVE *and* NEEDS_CHECK bindings,
    keyed on focal_keys *and* correction_targets. (Verified safe against the
    frozen GGA registry: no frozen case creates a sensitive NEEDS_CHECK, so this
    only affects the cross-turn case the single-turn fixtures never exercised.)

    Acts ONLY on Binding.exposure. Never touches conflict_status, verification,
    or any other Phase 1 / M4 state. Does nothing if the policy does not fire.
    """
    if not _turn_triggers_narrowing(tt):
        return
    touched = set(tt.focal_keys) | set(tt.correction_targets)
    for b in post_memory.bindings:
        if b.key in touched and b.conflict_status in (CS_ACTIVE, CS_NEEDS_CHECK):
            b.exposure = "narrow"


def run_with_gga(tt: TypedTurn, mem: MemoryStore, gga_on: bool) -> TurnResult:
    """Run the Phase 1 pipeline, then optionally apply the GGA exposure
    policy. GGA-off is a pure Phase 1 turn (no exposure mutation)."""
    result = run_phase1_turn(tt, mem)
    if gga_on:
        apply_gga_exposure_policy(tt, result.post_memory)
    return result
