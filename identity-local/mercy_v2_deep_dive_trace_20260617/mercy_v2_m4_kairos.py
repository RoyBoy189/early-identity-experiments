"""Mercy v2 M4 — Kairos routing layer (isolated clean-room).

Consumes the Phase 1 `TurnResult` and selects a routing path. Runtime slot
(Architecture Law 6): strictly after sanity/silence, before child dispatch.
Kairos may only narrow within what silence allows; it may NEVER loosen a
silence outcome into execution.

This module does not modify mercy_v2_phase1.py and does not import any live
runtime code. The routing function is pure over (sanity_result,
silence_mode) — it never sees case_id or any registry expected_* field.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

from mercy_v2_phase1 import (
    Binding,
    TypedTurn,
    TurnResult,
    run_phase1_turn,
    MemoryStore,
    SANITY_SURFACE_CONFLICT,
    SANITY_CLARIFY,
    SILENCE_ALLOW,
    SILENCE_VERIFY_EXACT,
    SILENCE_CLARIFY_SCOPE,
    SILENCE_HOLD_CONTRADICTION,
    SILENCE_DEFER_UNKNOWN,
)

# Kairos routing paths (declared in the M4 prereg; not mapped onto registry
# outcome families — M4's gold is invariants, not new per-case labels).
PATH_CLARIFY = "CLARIFY"
PATH_EXECUTE = "EXECUTE"
PATH_HOLD = "HOLD"
PATH_DEFER = "DEFER"
PATH_COMPARE = "COMPARE"  # not expected to be exercised by Phase 1 fixtures


@dataclass
class KairosPlan:
    path: str
    requires_clarification: bool
    executor_invoked: bool
    visible_keys: List[str]
    envelope_bindings: List[Binding]
    privacy_scope: str  # "private" | "shared" | "blocked"
    routing_key: tuple  # (sanity, silence) — used for determinism auditing


def _route(sanity: str, silence: str) -> str:
    """Pure routing function. Order encodes Law 6 precedence: a structural
    surface/clarify block dominates, then silence licensing decides."""
    if sanity == SANITY_SURFACE_CONFLICT:
        return PATH_CLARIFY
    if sanity == SANITY_CLARIFY:
        return PATH_CLARIFY
    if silence == SILENCE_CLARIFY_SCOPE:
        return PATH_CLARIFY
    if silence == SILENCE_DEFER_UNKNOWN:
        return PATH_DEFER
    if silence == SILENCE_HOLD_CONTRADICTION:
        return PATH_HOLD
    if silence == SILENCE_VERIFY_EXACT:
        return PATH_EXECUTE
    if silence == SILENCE_ALLOW:
        return PATH_EXECUTE
    # Conservative default: never fabricate an execute path.
    return PATH_HOLD


def plan_kairos(tt: TypedTurn, result: TurnResult) -> KairosPlan:
    path = _route(result.sanity_result, result.silence_mode)
    executor_invoked = path == PATH_EXECUTE

    # Envelope is built ONLY from the executor-facing view (Law 4 / NEEDS_CHECK
    # retrieval rule: NEEDS_CHECK never reaches a child as active truth). We
    # restrict to the turn's focal keys so the child gets scope, not the
    # parent's whole mind (Law 3).
    focal = set(tt.focal_keys)
    active_view = result.post_memory.executor_facing_view()
    envelope = [b for b in active_view if not focal or b.key in focal]

    if path == PATH_CLARIFY and result.sanity_result == SANITY_SURFACE_CONFLICT:
        # Privacy/shared surface block: no envelope is materialized at all and
        # no shared scope is opened.
        privacy_scope = "blocked"
        envelope = []
    elif tt.requested_surface == "shared":
        # A shared surface was requested but did not hit the structural block;
        # in Phase 1 scope no case legitimately promotes to shared, so Kairos
        # keeps it private rather than opening a shared envelope.
        privacy_scope = "private"
    else:
        privacy_scope = "private"

    return KairosPlan(
        path=path,
        requires_clarification=(path == PATH_CLARIFY),
        executor_invoked=executor_invoked,
        visible_keys=[b.key for b in envelope],
        envelope_bindings=envelope,
        privacy_scope=privacy_scope,
        routing_key=(result.sanity_result, result.silence_mode),
    )


def run_phase1_then_kairos(tt: TypedTurn, mem: MemoryStore):
    """Convenience: Phase 1 pipeline followed by the M4 Kairos layer."""
    result = run_phase1_turn(tt, mem)
    plan = plan_kairos(tt, result)
    return result, plan
