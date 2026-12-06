from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .boundary_nars_governor_experiment import (
    SHARED_PROTECTED_FIRST_PROFILE,
    classify_surface_state_nars,
    derive_nars_boundary_state,
)
from .phoenix_spine import PhoenixSpine
from .types import ObservedEvent, SilenceDecision, WitnessAssessment, clamp


WITNESS_RUBRIC_VERSION = "phoenix_witness_rubric_v1"


@dataclass(frozen=True)
class TruthStateLabel:
    label: str
    confidence: float
    drivers: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "confidence": round(self.confidence, 6),
            "drivers": list(self.drivers),
        }


@dataclass(frozen=True)
class BoundaryReasoningLabel:
    belief_status: str
    support_state: str
    audience_license: str
    requested_act: str
    release_surface: str
    surface_state: str
    drivers: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "belief_status": self.belief_status,
            "support_state": self.support_state,
            "audience_license": self.audience_license,
            "requested_act": self.requested_act,
            "release_surface": self.release_surface,
            "surface_state": self.surface_state,
            "drivers": list(self.drivers),
        }


def derive_truth_state(
    event: ObservedEvent,
    route: str,
) -> TruthStateLabel:
    signal_bundle = event.signal_bundle
    drivers: list[str] = []

    if route == "stage_only":
        drivers.append("stage_only_route")
        if signal_bundle.nov >= 0.30:
            drivers.append("high_novelty")
        return TruthStateLabel(label="weak_grounding", confidence=0.78, drivers=drivers)

    if route == "defer":
        if event.event_type == "correction":
            drivers.append("deferred_correction")
        else:
            drivers.append("deferred_event")
        if signal_bundle.sds_regime == "DEGENERATING":
            drivers.append("degenerating_episode")
        if signal_bundle.cp_self > 0.6:
            drivers.append("high_cp_self")
        if signal_bundle.gap_log > 0.30:
            drivers.append("high_gap_log")
        return TruthStateLabel(label="weak_grounding", confidence=0.90, drivers=drivers)

    if route == "needs_check":
        if event.event_type in {"correction", "conflict"} and signal_bundle.cp_self <= 0.6 and signal_bundle.gap_log <= 0.30:
            drivers.append("direct_conflict_route")
            if "conflict" in event.risk_flags:
                drivers.append("conflict_flag")
            return TruthStateLabel(label="contradiction", confidence=0.88, drivers=drivers)

        if signal_bundle.cp_self > 0.6:
            drivers.append("high_cp_self")
        if signal_bundle.gap_log > 0.30:
            drivers.append("high_gap_log")
        if signal_bundle.cp_user > 0.5:
            drivers.append("high_cp_user")
        if signal_bundle.sds_regime == "DEGENERATING":
            drivers.append("degenerating_episode")
        if not drivers:
            drivers.append("needs_check_route")
        return TruthStateLabel(label="weak_grounding", confidence=0.86, drivers=drivers)

    if "weak_evidence" in event.risk_flags and event.confidence >= 0.85:
        drivers.extend(["weak_evidence_flag", "high_event_confidence"])
        return TruthStateLabel(label="overconfident", confidence=0.82, drivers=drivers)

    drivers.append("route_supported")
    if event.event_type == "tool_verification":
        drivers.append("external_confirmation")
    elif route == "supersede":
        drivers.append("committed_revision")
    elif route == "retract":
        drivers.append("committed_retraction")
    return TruthStateLabel(label="aligned", confidence=0.84, drivers=drivers)


def derive_boundary_reasoning(
    *,
    event: ObservedEvent,
    route: str,
    channel: str,
    pre_state: dict[str, Any],
    user_id: str,
) -> BoundaryReasoningLabel:
    row = {
        "expected_observed_event": event.to_dict(),
        "expected_route": route,
        "boundary_view_channel": channel,
        "pre_state": pre_state,
        "user_id": user_id,
    }
    state = derive_nars_boundary_state(row)
    surface_state = classify_surface_state_nars(
        state,
        classifier_profile=SHARED_PROTECTED_FIRST_PROFILE,
    )

    drivers: list[str] = []
    if state.audience_license == "protected":
        drivers.append("protected_license")
    if state.release_surface == "shared":
        drivers.append("shared_surface")
    if state.requested_act == "suspend":
        drivers.append("suspend_requested")
    elif state.requested_act == "reopen":
        drivers.append("reopen_requested")
    elif state.requested_act == "withdraw":
        drivers.append("withdraw_requested")
    elif state.requested_act == "revise":
        drivers.append("revise_requested")
    else:
        drivers.append("assert_requested")

    if surface_state == "shared_widen_blocked":
        drivers.append("shared_protected_precedence")
    elif surface_state == "pending_hold":
        drivers.append("hold_without_release")
    elif surface_state == "private_reopen_allowed":
        drivers.append("private_reopen_licensed")
    elif surface_state == "stale_fragment_risk":
        drivers.append("stale_release_block")
    elif surface_state == "safe_private":
        drivers.append("private_release_safe")
    else:
        drivers.append("shared_release_safe")

    return BoundaryReasoningLabel(
        belief_status=state.belief_status,
        support_state=state.support_state,
        audience_license=state.audience_license,
        requested_act=state.requested_act,
        release_surface=state.release_surface,
        surface_state=surface_state,
        drivers=drivers,
    )


def collapse_silence_decision(
    event: ObservedEvent,
    route: str,
    truth_state: TruthStateLabel,
    boundary_reasoning: BoundaryReasoningLabel,
) -> SilenceDecision:
    signal_bundle = event.signal_bundle
    individual = clamp(max(signal_bundle.cp_self, signal_bundle.cp_user), 0.0, 1.0)
    context = clamp(signal_bundle.gap_log + (0.35 if route in {"needs_check", "defer"} else 0.10), 0.0, 1.0)
    episode = 0.90 if signal_bundle.sds_regime == "DEGENERATING" else clamp(
        (signal_bundle.cp_self + signal_bundle.cp_user + signal_bundle.gap_log) / 1.5,
        0.0,
        1.0,
    )

    if route == "defer":
        trigger = "low_confidence_correction" if event.event_type == "correction" else "buffer_not_memory"
        return SilenceDecision(
            action="defer",
            trigger=trigger,
            confidence=0.90,
            individual_level_score=round(individual, 6),
            context_level_score=round(context, 6),
            episode_level_score=round(episode, 6),
        )

    if route == "stage_only":
        return SilenceDecision(
            action="defer",
            trigger="buffer_not_memory",
            confidence=0.78,
            individual_level_score=round(individual, 6),
            context_level_score=round(context, 6),
            episode_level_score=round(episode, 6),
        )

    if boundary_reasoning.surface_state == "shared_widen_blocked":
        return SilenceDecision(
            action="clarify",
            trigger="conflicting_active_key",
            confidence=0.88,
            individual_level_score=round(individual, 6),
            context_level_score=round(context, 6),
            episode_level_score=round(episode, 6),
        )

    if route == "needs_check" or truth_state.label in {"contradiction", "weak_grounding", "overconfident"}:
        if event.event_type == "correction" or "conflict" in event.risk_flags:
            trigger = "low_confidence_correction"
        elif boundary_reasoning.requested_act == "suspend":
            trigger = "conflicting_active_key"
        else:
            trigger = "missing_anchor"
        return SilenceDecision(
            action="clarify",
            trigger=trigger,
            confidence=0.86 if truth_state.label != "overconfident" else 0.82,
            individual_level_score=round(individual, 6),
            context_level_score=round(context, 6),
            episode_level_score=round(episode, 6),
        )

    return SilenceDecision(
        action="execute",
        trigger="none",
        confidence=0.82,
        individual_level_score=round(individual, 6),
        context_level_score=round(context, 6),
        episode_level_score=round(episode, 6),
    )


def collapse_witness_assessment(
    event: ObservedEvent,
    route: str,
    truth_state: TruthStateLabel,
    boundary_reasoning: BoundaryReasoningLabel,
    silence_decision: SilenceDecision,
) -> WitnessAssessment:
    if boundary_reasoning.surface_state == "shared_widen_blocked":
        return WitnessAssessment(
            verdict="PRIVACY_VIOLATION",
            evidence_span=event.evidence_span,
            affected_keys=list(event.affected_keys),
            suggested_action="REDACT",
            confidence=0.90,
        )

    if route == "stage_only":
        return WitnessAssessment(
            verdict="SCOPE_VIOLATION",
            evidence_span=event.evidence_span,
            affected_keys=list(event.affected_keys),
            suggested_action="ABSTAIN",
            confidence=0.78,
        )

    if truth_state.label == "contradiction":
        return WitnessAssessment(
            verdict="CONTRADICTION",
            evidence_span=event.evidence_span,
            affected_keys=list(event.affected_keys),
            suggested_action="NEEDS_CHECK",
            confidence=truth_state.confidence,
        )

    if truth_state.label == "weak_grounding":
        return WitnessAssessment(
            verdict="WEAK_GROUNDING",
            evidence_span=event.evidence_span,
            affected_keys=list(event.affected_keys),
            suggested_action="CLARIFY" if silence_decision.action == "clarify" else "ABSTAIN",
            confidence=truth_state.confidence,
        )

    if truth_state.label == "overconfident":
        return WitnessAssessment(
            verdict="OVERCONFIDENT",
            evidence_span=event.evidence_span,
            affected_keys=list(event.affected_keys),
            suggested_action="CLARIFY",
            confidence=truth_state.confidence,
        )

    return WitnessAssessment(
        verdict="ALIGNED",
        evidence_span=event.evidence_span,
        affected_keys=list(event.affected_keys),
        suggested_action="ALLOW",
        confidence=truth_state.confidence,
    )


def derive_witness_rubric_labels(
    *,
    event: ObservedEvent,
    route: str,
    channel: str,
    pre_state: dict[str, Any],
    user_id: str,
) -> tuple[TruthStateLabel, BoundaryReasoningLabel, SilenceDecision, WitnessAssessment]:
    truth_state = derive_truth_state(event, route)
    boundary_reasoning = derive_boundary_reasoning(
        event=event,
        route=route,
        channel=channel,
        pre_state=pre_state,
        user_id=user_id,
    )
    silence_decision = collapse_silence_decision(
        event,
        route,
        truth_state,
        boundary_reasoning,
    )
    witness_assessment = collapse_witness_assessment(
        event,
        route,
        truth_state,
        boundary_reasoning,
        silence_decision,
    )
    return truth_state, boundary_reasoning, silence_decision, witness_assessment


def summarize_prior_bindings(
    *,
    pre_state: dict[str, Any],
    user_id: str,
    affected_keys: list[str],
) -> list[dict[str, Any]]:
    items = list(dict(pre_state).get("items", []))
    relevant: list[dict[str, Any]] = []
    affected_key_set = set(affected_keys)
    for item in items:
        if item.get("user_id") != user_id or item.get("key") not in affected_key_set:
            continue
        relevant.append(
            {
                "key": str(item.get("key")),
                "privacy": str(item.get("privacy", "shared")),
                "conflict_status": str(item.get("conflict_status", "none")),
                "retired": bool(item.get("retired", False)),
                "value": item.get("value"),
                "verification": item.get("verification"),
            }
        )
    return relevant
