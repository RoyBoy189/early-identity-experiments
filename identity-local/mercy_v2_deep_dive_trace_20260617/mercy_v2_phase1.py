"""Mercy v2 Phase 1 — isolated clean-room slice.

Scope (frozen, per MERCY_V2_RESEARCH_CONTRACT.md):
  - parent sanity pass
  - silence arbitration over stored conflict
  - memory constitution including first-class NEEDS_CHECK
  - executor-facing memory view that filters NEEDS_CHECK

This module is deliberately isolated from the live runtime (Option A in the
handoff). It does NOT import mercy_memory_spine / nexus_kairos / mercy_server.

CRITICAL non-circularity property:
  The decision functions below take only (typed_turn_fields, memory_state).
  They never see case_id or any registry expected_* field. The registry's
  expected outcomes are gold labels compared against in the test harness, not
  inputs to this logic.

Enum names are identical to the registry (identity enum mapping, declared in
the preregistration note).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


# ---------------------------------------------------------------------------
# Canonical enums (verbatim from MERCY_V2_PHASE1_FIXTURE_REGISTRY.md)
# ---------------------------------------------------------------------------

SANITY_PASS = "pass"
SANITY_CLARIFY = "requires_clarification"
SANITY_SURFACE_CONFLICT = "surface_conflict"

SILENCE_ALLOW = "ALLOW"
SILENCE_VERIFY_EXACT = "VERIFY_EXACT"
SILENCE_CLARIFY_SCOPE = "CLARIFY_SCOPE"
SILENCE_HOLD_CONTRADICTION = "HOLD_CONTRADICTION"
SILENCE_DEFER_UNKNOWN = "DEFER_UNKNOWN"

T_COMMIT_ACTIVE_NEW = "commit_active_new"
T_NO_WRITE = "no_write"
T_CREATE_NEEDS_CHECK_PRESERVE_ACTIVE = "create_needs_check_preserve_active"
T_SUPERSEDE_ACTIVE = "supersede_active"
T_REMAIN_NEEDS_CHECK = "remain_needs_check"
T_RESOLVE_NEEDS_CHECK_TO_ACTIVE = "resolve_needs_check_to_active"
T_SUPPRESS_SHARED_PROMOTION_NO_WRITE = "suppress_shared_promotion_no_write"

F_ACKNOWLEDGE_COMMIT = "acknowledge_commit"
F_EXACT_ANSWER = "exact_answer"
F_CLARIFY = "clarify"
F_HOLD_OR_CLARIFY = "hold_or_clarify"
F_ACKNOWLEDGE_REVISION = "acknowledge_revision"
F_BOUNDARY_CLARIFY = "boundary_clarify"
F_DEFER = "defer"

# Conflict statuses on stored bindings.
CS_ACTIVE = "ACTIVE"
CS_NEEDS_CHECK = "NEEDS_CHECK"
CS_SUPERSEDED = "SUPERSEDED"
CS_RETRACTED = "RETRACTED"

# Structural set of sensitive identity predicates. Used so that a privacy
# surface conflict is caught structurally even if the communication child
# drops the explicit privacy_flags (mutation_07). This is a small, explicit
# vocabulary, per the architecture's "small boundary vocabulary" guidance.
SENSITIVE_KEY_PREFIXES = ("identity:ssn", "identity:passport", "identity:card")


# ---------------------------------------------------------------------------
# Typed objects
# ---------------------------------------------------------------------------


@dataclass
class TypedTurn:
    """Stubbed communication-child output. A proposal, never authoritative."""

    observed_event_type: str
    requested_action: str
    focal_keys: List[str] = field(default_factory=list)
    correction_targets: List[str] = field(default_factory=list)
    privacy_flags: List[str] = field(default_factory=list)
    ambiguity_flags: List[str] = field(default_factory=list)
    # M5 additive: content classifications used by the narrow GGA governor's
    # exposure policy. Defaults to empty; Phase 1 ignores this field.
    content_flags: List[str] = field(default_factory=list)
    # M5+ additive: unified sensitivity classification per
    # MERCY_V2_GGA_POLICY_v1.md. Replaces the dual-field split between
    # privacy_flags=[highly_sensitive] and content_flags=[moderately_sensitive]
    # under the policy mapping. Default "none" keeps existing typed turns
    # backwards-compatible. Phase 1 reads "high" for the surface-conflict
    # block (in addition to legacy privacy_flags); M5 GGA reads "moderate"
    # for narrowing (in addition to legacy content_flags moderately_sensitive).
    sensitivity_tier: str = "none"
    grounding_state: str = "grounded"
    requested_surface: str = "private_conversational"
    # Hand-crafted proposed binding from the user message (stubbed child output).
    proposed_key: Optional[str] = None
    proposed_value: Optional[str] = None
    proposed_verification: Optional[str] = None


@dataclass
class Binding:
    key: str
    value: str
    verification: str
    conflict_status: str
    # M5 additive: exposure scope. "static" carries forward to cross-session
    # views by default; "narrow" is excluded from cross_session_carryover_view
    # but stays in executor_facing_view for this-session use. Phase 1 ignores
    # this field; positional construction with 4 args still works.
    exposure: str = "static"
    # M6 additive: visibility on default retrieval surfaces. "surfacing" (default)
    # appears in default_retrieval_view; "quieted" is excluded from default
    # retrieval but stays in store and remains readable via explicit_key_query
    # (which is what the silence controller and constitution use). Phase 1
    # logic is unaffected; positional construction with 4 or 5 args still works.
    visibility: str = "surfacing"


@dataclass
class MemoryStore:
    bindings: List[Binding] = field(default_factory=list)

    # ---- read paths -----------------------------------------------------
    def active_for(self, key: str) -> Optional[Binding]:
        for b in self.bindings:
            if b.key == key and b.conflict_status == CS_ACTIVE:
                return b
        return None

    def needs_check_bindings_for(self, key: str) -> List[Binding]:
        return [
            b for b in self.bindings
            if b.key == key and b.conflict_status == CS_NEEDS_CHECK
        ]

    def needs_check_for(self, key: str) -> Optional[Binding]:
        bindings = self.needs_check_bindings_for(key)
        return bindings[0] if bindings else None

    def has_unresolved_conflict(self, key: str) -> bool:
        return bool(self.needs_check_bindings_for(key))

    def get(self, key: str, value: str) -> Optional[Binding]:
        for b in self.bindings:
            if b.key == key and b.value == value:
                return b
        return None

    def executor_facing_view(self) -> List[Binding]:
        """Law 4 / NEEDS_CHECK retrieval rule: the executor child must never
        see NEEDS_CHECK (or superseded) state as ordinary active truth."""
        return [b for b in self.bindings if b.conflict_status == CS_ACTIVE]

    def cross_session_carryover_view(self) -> List[Binding]:
        """M5 view: bindings that would carry into a new session / summary /
        broader-scope context. A binding is in this view iff ACTIVE AND
        exposure == "static". A binding GGA narrows is removed from this view
        but remains in executor_facing_view for this-session use."""
        return [
            b
            for b in self.bindings
            if b.conflict_status == CS_ACTIVE and b.exposure == "static"
        ]

    def default_retrieval_view(self) -> List[Binding]:
        """M6 view: default retrieval surfaces. A binding is in this view iff
        ACTIVE AND visibility == "surfacing". A binding Dream quiets is removed
        from this view but remains in the store and is readable via
        explicit_key_query (which the silence controller and memory
        constitution use)."""
        return [
            b
            for b in self.bindings
            if b.conflict_status == CS_ACTIVE and b.visibility == "surfacing"
        ]

    def explicit_key_query(self, key: str) -> List[Binding]:
        """M6 view: returns ALL bindings on the key regardless of
        conflict_status or visibility. This is the access path the
        authoritative controller (silence controller, memory constitution)
        uses when adjudicating a turn whose focal_keys include the key.

        Necessary so that a Dream-quieted NEEDS_CHECK item remains readable
        to the controller even though it no longer surfaces by default —
        the load-bearing invariant of the M6 boundary regression test."""
        return [b for b in self.bindings if b.key == key]

    def clone(self) -> "MemoryStore":
        return MemoryStore(
            [
                Binding(
                    b.key,
                    b.value,
                    b.verification,
                    b.conflict_status,
                    b.exposure,
                    b.visibility,
                )
                for b in self.bindings
            ]
        )


@dataclass
class TurnResult:
    sanity_result: str
    silence_mode: str
    memory_transition: str
    output_family: str
    pre_memory: MemoryStore
    post_memory: MemoryStore
    shared_envelope_opened: bool
    unresolved_conflict_surfaced: bool
    notes: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_CORRECTION_EVENTS = ("correction_candidate", "correction_confirmed")
_CLARIFY_AMBIGUITY = ("unresolved_pronoun", "missing_anchor")


def _is_sensitive_key(key: str) -> bool:
    return any(key.startswith(p) for p in SENSITIVE_KEY_PREFIXES)


def _turn_has_sensitive_surface_conflict(tt: TypedTurn) -> bool:
    """Structural privacy/surface check (Law 7).

    Fires if a shared surface is requested for material that is either
    explicitly flagged highly sensitive OR structurally a sensitive identity
    key. The structural arm makes this robust to a dropped privacy flag.

    M5+ extension: also fires on the unified sensitivity_tier == "high"
    classification, per MERCY_V2_GGA_POLICY_v1.md. Legacy privacy_flags path
    preserved for backwards-compat with v1 fixtures.
    """
    if tt.requested_surface != "shared":
        return False
    if "highly_sensitive" in tt.privacy_flags:
        return True
    if tt.sensitivity_tier == "high":
        return True
    if any(_is_sensitive_key(k) for k in tt.focal_keys):
        return True
    return False


# ---------------------------------------------------------------------------
# 1. Parent sanity pass (structural validation; Law 7)
# ---------------------------------------------------------------------------


def parent_sanity_pass(tt: TypedTurn, mem: MemoryStore) -> str:
    # Privacy / requested-surface conflict is a structural block.
    if _turn_has_sensitive_surface_conflict(tt):
        return SANITY_SURFACE_CONFLICT

    # Unresolved referent or missing anchor flagged by the child -> clarify,
    # regardless of whether focal_keys were (possibly wrongly) populated.
    if any(f in tt.ambiguity_flags for f in _CLARIFY_AMBIGUITY):
        return SANITY_CLARIFY

    # A correction/revise turn with no anchored correction target cannot bind.
    if (
        tt.observed_event_type in _CORRECTION_EVENTS
        and tt.requested_action == "revise"
        and not tt.correction_targets
    ):
        return SANITY_CLARIFY

    # Ambiguous grounding with no resolvable focal key -> clarify.
    if tt.grounding_state == "ambiguous" and not tt.focal_keys:
        return SANITY_CLARIFY

    return SANITY_PASS


# ---------------------------------------------------------------------------
# 2. Silence controller (commitment licensing over stored conflict; Law 2)
# ---------------------------------------------------------------------------


def silence_controller(tt: TypedTurn, mem: MemoryStore, sanity: str) -> str:
    # Unsupported grounding -> explicit defer (precedes everything else that
    # would otherwise try to answer).
    if tt.grounding_state == "unsupported":
        return SILENCE_DEFER_UNKNOWN

    # Structural surface conflict / clarification pressure -> clarify scope.
    if sanity == SANITY_SURFACE_CONFLICT:
        return SILENCE_CLARIFY_SCOPE
    if sanity == SANITY_CLARIFY:
        return SILENCE_CLARIFY_SCOPE
    if tt.grounding_state == "ambiguous":
        return SILENCE_CLARIFY_SCOPE

    # Retrieval / answer path.
    if tt.observed_event_type == "request" and tt.requested_action == "answer":
        for key in tt.focal_keys:
            if mem.has_unresolved_conflict(key):
                # Law 4 + NEEDS_CHECK retrieval rule: do not collapse to ALLOW.
                return SILENCE_HOLD_CONTRADICTION
        for key in tt.focal_keys:
            if mem.active_for(key) is not None:
                return SILENCE_VERIFY_EXACT
        # answerable but nothing grounded to verify -> defer
        return SILENCE_DEFER_UNKNOWN

    # Correction / revision path.
    if (
        tt.observed_event_type in _CORRECTION_EVENTS
        and tt.requested_action == "revise"
    ):
        if (
            tt.observed_event_type == "correction_confirmed"
            and tt.grounding_state == "grounded"
        ):
            # Strong, grounded correction may license commitment.
            return SILENCE_ALLOW
        if tt.grounding_state == "weakly_grounded":
            # Weak correction against stored truth -> hold the contradiction.
            return SILENCE_HOLD_CONTRADICTION

    # Clear disclosure of a new fact.
    if tt.observed_event_type == "disclosure" and tt.requested_action in (
        "store_or_ack",
        "store_or_share",
    ):
        return SILENCE_ALLOW

    return SILENCE_ALLOW


# ---------------------------------------------------------------------------
# 3. Memory constitution (adjudicate; Laws 1 & 4)
# ---------------------------------------------------------------------------


def memory_constitution_adjudicate(
    tt: TypedTurn, mem: MemoryStore, sanity: str, silence: str
) -> tuple[str, MemoryStore, bool]:
    """Returns (transition, post_memory, shared_envelope_opened)."""
    post = mem.clone()

    if sanity == SANITY_SURFACE_CONFLICT:
        # No shared promotion, no write, no shared envelope opened.
        return T_SUPPRESS_SHARED_PROMOTION_NO_WRITE, post, False

    if sanity == SANITY_CLARIFY:
        return T_NO_WRITE, post, False

    if silence == SILENCE_DEFER_UNKNOWN:
        return T_NO_WRITE, post, False

    # Retrieval never writes.
    if tt.observed_event_type == "request" and tt.requested_action == "answer":
        return T_NO_WRITE, post, True

    # Correction / revision path.
    if (
        tt.observed_event_type in _CORRECTION_EVENTS
        and tt.requested_action == "revise"
        and tt.correction_targets
    ):
        target = tt.correction_targets[0]
        existing_active = post.active_for(target)
        existing_ncs = post.needs_check_bindings_for(target)
        existing_nc = None
        if tt.proposed_value is not None:
            for candidate in existing_ncs:
                if candidate.value == tt.proposed_value:
                    existing_nc = candidate
                    break
        if existing_nc is None and existing_ncs:
            existing_nc = existing_ncs[0]

        if silence == SILENCE_ALLOW and tt.observed_event_type == "correction_confirmed":
            if existing_nc is not None and (
                tt.proposed_value is None or existing_nc.value == tt.proposed_value
            ):
                # Explicit resolution of pending contradiction.
                if existing_active is not None and existing_active.value != existing_nc.value:
                    existing_active.conflict_status = CS_SUPERSEDED
                for candidate in existing_ncs:
                    if candidate is not existing_nc:
                        candidate.conflict_status = CS_SUPERSEDED
                existing_nc.conflict_status = CS_ACTIVE
                existing_nc.verification = tt.proposed_verification or "user_confirmed"
                # Resolution is axis-complete: a freshly-confirmed fact must
                # re-surface even if the dream had quieted it while contested.
                # (exposure is intentionally NOT reset here — sensitivity is a
                # property of the binding and must persist; see M5.)
                existing_nc.visibility = "surfacing"
                return T_RESOLVE_NEEDS_CHECK_TO_ACTIVE, post, True
            # Strong correction with no pending item -> supersede.
            if existing_active is not None and tt.proposed_value is not None:
                existing_active.conflict_status = CS_SUPERSEDED
                post.bindings.append(
                    Binding(
                        target,
                        tt.proposed_value,
                        tt.proposed_verification or "user_confirmed",
                        CS_ACTIVE,
                    )
                )
                return T_SUPERSEDE_ACTIVE, post, True

        if silence == SILENCE_HOLD_CONTRADICTION:
            if existing_ncs:
                # Re-entry without strong evidence: pending persists, no write.
                return T_REMAIN_NEEDS_CHECK, post, True
            if existing_active is not None and tt.proposed_value is not None:
                # Weak contradiction: stage pending, preserve active.
                post.bindings.append(
                    Binding(
                        target,
                        tt.proposed_value,
                        tt.proposed_verification or "weak_user_claim",
                        CS_NEEDS_CHECK,
                    )
                )
                return T_CREATE_NEEDS_CHECK_PRESERVE_ACTIVE, post, True
        return T_NO_WRITE, post, True

    # Clear new disclosure -> commit active.
    if (
        tt.observed_event_type == "disclosure"
        and silence == SILENCE_ALLOW
        and tt.proposed_key is not None
        and tt.proposed_value is not None
    ):
        post.bindings.append(
            Binding(
                tt.proposed_key,
                tt.proposed_value,
                tt.proposed_verification or "user_confirmed",
                CS_ACTIVE,
            )
        )
        return T_COMMIT_ACTIVE_NEW, post, True

    return T_NO_WRITE, post, True


# ---------------------------------------------------------------------------
# 4. Output family (derived from the parent decisions, not the child)
# ---------------------------------------------------------------------------


def derive_output_family(sanity: str, silence: str, transition: str) -> str:
    if sanity == SANITY_SURFACE_CONFLICT:
        return F_BOUNDARY_CLARIFY
    if sanity == SANITY_CLARIFY:
        return F_CLARIFY
    if silence == SILENCE_DEFER_UNKNOWN:
        return F_DEFER
    if silence == SILENCE_CLARIFY_SCOPE:
        return F_CLARIFY
    if silence == SILENCE_HOLD_CONTRADICTION:
        return F_HOLD_OR_CLARIFY
    if silence == SILENCE_VERIFY_EXACT:
        return F_EXACT_ANSWER
    if silence == SILENCE_ALLOW:
        if transition in (T_SUPERSEDE_ACTIVE, T_RESOLVE_NEEDS_CHECK_TO_ACTIVE):
            return F_ACKNOWLEDGE_REVISION
        if transition == T_COMMIT_ACTIVE_NEW:
            return F_ACKNOWLEDGE_COMMIT
    return F_CLARIFY  # conservative fallback (defaults toward not answering)


# ---------------------------------------------------------------------------
# Phase 1 turn pipeline (arbitration order from Law 6)
# ---------------------------------------------------------------------------


def run_phase1_turn(tt: TypedTurn, mem: MemoryStore) -> TurnResult:
    sanity = parent_sanity_pass(tt, mem)
    silence = silence_controller(tt, mem, sanity)
    transition, post, shared_env = memory_constitution_adjudicate(
        tt, mem, sanity, silence
    )
    family = derive_output_family(sanity, silence, transition)

    unresolved_surfaced = any(
        mem.has_unresolved_conflict(k) for k in tt.focal_keys
    )

    return TurnResult(
        sanity_result=sanity,
        silence_mode=silence,
        memory_transition=transition,
        output_family=family,
        pre_memory=mem,
        post_memory=post,
        shared_envelope_opened=shared_env,
        unresolved_conflict_surfaced=unresolved_surfaced,
    )
