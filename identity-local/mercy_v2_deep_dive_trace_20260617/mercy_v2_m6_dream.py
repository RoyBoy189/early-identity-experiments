"""Mercy v2 M6 — Dream maintenance bridge, isolated clean-room.

Scope (frozen, per MERCY_V2_DREAM_FIXTURE_REGISTRY_v1.md):
  - read accumulated StagedBundles, each carrying explicit bundle_silence_origin
  - quiet inactive NEEDS_CHECK bindings (set visibility="quieted") on the
    operational signal of focal-key inactivity across recent turns
  - NEVER mutate Binding.conflict_status, value, key, verification, or exposure
  - NEVER create or remove a binding
  - NEVER recompute silence metadata at runtime (read it from the bundle)

The decision rule is a pure function of (memory, bundles, focal_key_history).
It never sees case_id or any registry expected_* field.

The memory constitution still owns all conflict_status / value transitions;
Dream is maintenance only. The silence controller still adjudicates turns
through Phase 1; Dream changes only what surfaces by default vs. what
requires explicit-key access (the M6 case_06 boundary regression).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

from mercy_v2_phase1 import (
    CS_NEEDS_CHECK,
    MemoryStore,
    TurnResult,
)


# Maintenance threshold: a NEEDS_CHECK binding whose key has not been focal in
# the last `INACTIVITY_THRESHOLD` turns is quieted. Frozen at 3 here based on
# the registry's case_02 sequence (5 turns total, NEEDS_CHECK created on turn
# 1, turns 2-5 not focal -> 4 turns of inactivity, comfortably above 3).
INACTIVITY_THRESHOLD = 3


@dataclass
class StagedBundle:
    """Per-turn bundle whose metadata Dream consumes at maintenance time.

    bundle_silence_origin is set at staging time (read off the adjudicated
    TurnResult.silence_mode) and is NOT recomputed by Dream.
    """

    turn_index: int
    focal_keys: List[str]
    bundle_silence_origin: str  # ALLOW / VERIFY_EXACT / CLARIFY_SCOPE / HOLD_CONTRADICTION / DEFER_UNKNOWN
    memory_transition: str  # for audit; informational, not consumed in v1


def stage_bundle_from_turn(turn_index: int, result: TurnResult, focal_keys: List[str]) -> StagedBundle:
    """Convenience: snapshot the bundle metadata from a Phase 1 TurnResult.
    Called at staging time, so bundle_silence_origin is fixed forever after."""
    return StagedBundle(
        turn_index=turn_index,
        focal_keys=list(focal_keys),
        bundle_silence_origin=result.silence_mode,
        memory_transition=result.memory_transition,
    )


def apply_dream_maintenance(
    memory: MemoryStore,
    bundles: List[StagedBundle],
    focal_key_history: List[List[str]],
    inactivity_threshold: int = INACTIVITY_THRESHOLD,
) -> None:
    """Mutate memory by setting visibility="quieted" on inactive NEEDS_CHECK
    bindings. Does NOT touch conflict_status, value, exposure, verification,
    or any ACTIVE binding's visibility.

    Inactivity rule: a NEEDS_CHECK binding's key must NOT appear in the focal
    keys of any of the last `inactivity_threshold` turns. If the sequence is
    shorter than the threshold, no quieting occurs (insufficient signal).
    """
    if len(focal_key_history) < inactivity_threshold:
        return

    recent_focal: set[str] = set()
    for keys in focal_key_history[-inactivity_threshold:]:
        recent_focal.update(keys)

    for b in memory.bindings:
        if b.conflict_status == CS_NEEDS_CHECK and b.key not in recent_focal:
            b.visibility = "quieted"

    # Bundles are read here for the audit / authority chain but in v1 the
    # quieting decision is driven entirely by focal_key_history. The bundle
    # metadata's binding role is structural: it documents that Dream's reads
    # are from a frozen metadata source, not a recomputed turn-trace.
    _ = bundles  # held by reference; consumed only for structural intent
