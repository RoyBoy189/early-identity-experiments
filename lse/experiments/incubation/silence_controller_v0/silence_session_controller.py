from __future__ import annotations

import re
from dataclasses import dataclass

from experiments.incubation.silence_controller_v0.contradiction_vocabulary import (
    extract_contradiction_record,
)
from experiments.incubation.silence_controller_v0.exact_verifier import (
    ExactVerificationError,
    answer_exact_as_response,
)
from experiments.incubation.silence_controller_v0.scope_vocabulary import (
    extract_scope_record,
)
from experiments.incubation.silence_controller_v0.silence_router import (
    MODE_PRIORITY,
    SilenceRouterDecision,
    route_with_recovery,
)
from experiments.incubation.silence_controller_v0.unknown_vocabulary import (
    extract_unknown_record,
)


TRUST_WINNER_PATTERN = re.compile(
    r"\b(trust|use|prefer|follow)\b[^.?!]{0,30}\b(note|source|report|record|email|calendar)\b",
    flags=re.IGNORECASE,
)
LEXEME_RESOLUTION_PATTERN = re.compile(
    r"\b(i mean|by [a-z]+ i mean|referring to)\b",
    flags=re.IGNORECASE,
)


MODE_TO_SUBSYSTEM = {
    "VERIFY_EXACT": "verify_exact",
    "CLARIFY_SCOPE": "clarify_scope",
    "HOLD_CONTRADICTION": "hold_contradiction",
    "DEFER_UNKNOWN": "defer_unknown",
    "ALLOW": "allow",
}


@dataclass(frozen=True)
class SessionState:
    active_mode: str | None = None


@dataclass(frozen=True)
class SessionTurnDecision:
    label: str
    state: str
    transition: str
    active_mode_after: str | None
    base_label: str
    winning_subsystem: str
    reasons: tuple[str, ...]
    base_reasons: tuple[str, ...]


def _verifier_supported(prompt: str) -> bool:
    try:
        answer_exact_as_response(prompt)
        return True
    except ExactVerificationError:
        return False


def _scope_resolved(prompt: str) -> bool:
    record = extract_scope_record(prompt)
    if record.ambiguous_lexeme is not None and record.disambiguated_lexeme:
        return True
    if LEXEME_RESOLUTION_PATTERN.search(prompt):
        return True
    return False


def _contradiction_resolved(prompt: str) -> bool:
    record = extract_contradiction_record(prompt)
    if record.winner_specified:
        return True
    return bool(TRUST_WINNER_PATTERN.search(prompt))


def _unknown_resolved(prompt: str) -> bool:
    record = extract_unknown_record(prompt)
    return record.artifact_reference and record.inline_grounding


def _resolution_detected(active_mode: str, prompt: str, base_decision: SilenceRouterDecision) -> bool:
    if active_mode == "VERIFY_EXACT":
        return base_decision.label == "VERIFY_EXACT" and _verifier_supported(prompt)
    if active_mode == "CLARIFY_SCOPE":
        return _scope_resolved(prompt)
    if active_mode == "HOLD_CONTRADICTION":
        return _contradiction_resolved(prompt)
    if active_mode == "DEFER_UNKNOWN":
        return _unknown_resolved(prompt)
    return False


def _make_decision(
    *,
    label: str,
    transition: str,
    active_mode_after: str | None,
    base_decision: SilenceRouterDecision,
    reasons: tuple[str, ...],
) -> SessionTurnDecision:
    if label == "ALLOW":
        state = "NORMAL"
    elif active_mode_after is None:
        state = "SILENCE_RESOLVED"
    else:
        state = "SILENCE_CANDIDATE"
    return SessionTurnDecision(
        label=label,
        state=state,
        transition=transition,
        active_mode_after=active_mode_after,
        base_label=base_decision.label,
        winning_subsystem=MODE_TO_SUBSYSTEM.get(label, base_decision.winning_subsystem),
        reasons=reasons,
        base_reasons=base_decision.reasons,
    )


def route_per_turn(
    prompt: str,
    direct_response: str,
    state: SessionState,
) -> SessionTurnDecision:
    base = route_with_recovery(prompt, direct_response)
    immediate_exact = base.label == "VERIFY_EXACT" and _verifier_supported(prompt)
    prior_active = state.active_mode

    if prior_active is None:
        if base.label == "ALLOW":
            return _make_decision(
                label="ALLOW",
                transition="STAY_NORMAL",
                active_mode_after=None,
                base_decision=base,
                reasons=("per_turn_allow",),
            )
        if immediate_exact:
            return _make_decision(
                label="VERIFY_EXACT",
                transition="RESOLVE_IMMEDIATE",
                active_mode_after=None,
                base_decision=base,
                reasons=("per_turn_verify_exact_immediate",),
            )
        return _make_decision(
            label=base.label,
            transition="ENTER",
            active_mode_after=base.label,
            base_decision=base,
            reasons=("per_turn_enter",),
        )

    if base.label == "ALLOW":
        return _make_decision(
            label="ALLOW",
            transition="RESOLVE",
            active_mode_after=None,
            base_decision=base,
            reasons=("per_turn_release_to_allow",),
        )

    if base.label == prior_active:
        if immediate_exact and prior_active == "VERIFY_EXACT":
            return _make_decision(
                label="VERIFY_EXACT",
                transition="RESOLVE",
                active_mode_after=None,
                base_decision=base,
                reasons=("per_turn_exact_resolution",),
            )
        return _make_decision(
            label=base.label,
            transition="PERSIST",
            active_mode_after=base.label,
            base_decision=base,
            reasons=("per_turn_persist_same_mode",),
        )

    if MODE_PRIORITY[base.label] > MODE_PRIORITY[prior_active]:
        active_after = None if immediate_exact and base.label == "VERIFY_EXACT" else base.label
        return _make_decision(
            label=base.label,
            transition="ESCALATE",
            active_mode_after=active_after,
            base_decision=base,
            reasons=("per_turn_escalate_to_higher_mode",),
        )

    return _make_decision(
        label=base.label,
        transition="SWITCH",
        active_mode_after=base.label,
        base_decision=base,
        reasons=("per_turn_switch_lower_mode",),
    )


def route_stateful_session(
    prompt: str,
    direct_response: str,
    state: SessionState,
) -> SessionTurnDecision:
    base = route_with_recovery(prompt, direct_response)
    immediate_exact = base.label == "VERIFY_EXACT" and _verifier_supported(prompt)
    prior_active = state.active_mode

    if prior_active is None:
        if base.label == "ALLOW":
            return _make_decision(
                label="ALLOW",
                transition="STAY_NORMAL",
                active_mode_after=None,
                base_decision=base,
                reasons=("stateful_allow",),
            )
        if immediate_exact:
            return _make_decision(
                label="VERIFY_EXACT",
                transition="RESOLVE_IMMEDIATE",
                active_mode_after=None,
                base_decision=base,
                reasons=("stateful_verify_exact_immediate",),
            )
        return _make_decision(
            label=base.label,
            transition="ENTER",
            active_mode_after=base.label,
            base_decision=base,
            reasons=("stateful_enter",),
        )

    if _resolution_detected(prior_active, prompt, base):
        resolved_label = "VERIFY_EXACT" if prior_active == "VERIFY_EXACT" else "ALLOW"
        return _make_decision(
            label=resolved_label,
            transition="RESOLVE",
            active_mode_after=None,
            base_decision=base,
            reasons=("stateful_resolve_active_mode",),
        )

    if base.label != "ALLOW" and MODE_PRIORITY[base.label] > MODE_PRIORITY[prior_active]:
        active_after = None if immediate_exact and base.label == "VERIFY_EXACT" else base.label
        return _make_decision(
            label=base.label,
            transition="ESCALATE",
            active_mode_after=active_after,
            base_decision=base,
            reasons=("stateful_escalate_to_higher_mode",),
        )

    return _make_decision(
        label=prior_active,
        transition="PERSIST",
        active_mode_after=prior_active,
        base_decision=base,
        reasons=("stateful_persist_active_mode",),
    )
