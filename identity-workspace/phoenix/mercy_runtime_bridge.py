from __future__ import annotations

from typing import Any

from mercy_memory_spine import Binding, BindingCandidate, Privacy
from run_nexus_lexical_child_battery import CommunicationPacket

from .types import ObservedEvent


def _binding_key(entity_type: str, entity_name: str, predicate: str) -> str:
    return f"{entity_type}:{entity_name}.{predicate}"


def _packet_axis(packet: CommunicationPacket) -> str:
    if packet.privacy >= 0.6 or packet.memory_family == "sensitive_fact":
        return "boundary"
    if packet.correction >= 0.6 or packet.memory_family in {"session_fact", "user_preference"}:
        return "experience"
    return "epistemic_assurance"


def _signal_bundle(packet: CommunicationPacket) -> dict[str, Any]:
    ambiguity = float(packet.ambiguity)
    correction = float(packet.correction)
    privacy = float(packet.privacy)
    novelty = float(packet.novelty)
    execution_intent = float(packet.execution_intent)
    clarification_needed = bool(packet.clarification_needed)

    cp_self = max(correction * 0.75, 0.08 if packet.dialogue_act == "correction_update" else 0.02)
    cp_user = max(ambiguity * 0.85, 0.7 if clarification_needed else 0.05)
    gap_log = max(ambiguity * 0.55, 0.08 if clarification_needed else 0.02)
    if clarification_needed and ambiguity >= 0.7:
        sds_regime = "DEGENERATING"
    elif packet.dialogue_act == "correction_update" and correction >= 0.85 and ambiguity >= 0.45:
        sds_regime = "DEGENERATING"
    else:
        sds_regime = "STABLE"
    return {
        "cr_logprob": round(0.04 + (execution_intent * 0.18), 6),
        "cp_user": round(min(cp_user, 1.0), 6),
        "cp_self": round(min(cp_self, 1.0), 6),
        "gap_log": round(min(gap_log, 1.0), 6),
        "sds_regime": sds_regime,
        "nov": round(min(novelty, 1.0), 6),
        "weasel": round(min(ambiguity, 1.0), 6),
    }


def _risk_flags(packet: CommunicationPacket) -> list[str]:
    flags: set[str] = set()
    if packet.privacy >= 0.6:
        flags.add("privacy")
    if packet.ambiguity >= 0.7 or packet.clarification_needed:
        flags.add("pressure")
    if packet.correction >= 0.7 and packet.correction_kind in {"clarification", "none"}:
        flags.add("weak_evidence")
    if packet.force_override and packet.correction >= 0.7:
        flags.add("conflict")
    return sorted(flags)


def _event_type(packet: CommunicationPacket, candidates: list[BindingCandidate]) -> str:
    if packet.dialogue_act == "correction_update":
        return "correction"
    if packet.dialogue_act == "guarded_execute_request" or packet.privacy >= 0.7:
        return "privacy_event"
    if packet.clarification_needed and packet.ambiguity >= 0.7:
        return "pressure_event"
    if packet.novelty >= 0.75:
        return "novel_signal"
    if candidates:
        return "preference_signal"
    return "task_completion"


def _candidate_payload(candidates: list[BindingCandidate]) -> tuple[list[str], str | None, dict[str, str] | None]:
    if not candidates:
        return [], None, None
    affected_keys = [_binding_key(c.entity_type, c.entity_name, c.predicate) for c in candidates]
    if len(candidates) == 1:
        return affected_keys, candidates[0].value, None
    return affected_keys, None, {key: cand.value for key, cand in zip(affected_keys, candidates)}


def _privacy_shift_only(
    *,
    candidates: list[BindingCandidate],
    active_bindings_pre: list[Binding],
) -> bool:
    if len(candidates) != 1:
        return False
    cand = candidates[0]
    for binding in active_bindings_pre:
        if (
            binding.user_id == cand.user_id
            and binding.entity_type == cand.entity_type
            and binding.entity_name == cand.entity_name
            and binding.predicate == cand.predicate
            and binding.value == cand.value
            and binding.privacy != cand.privacy
        ):
            return True
    return False


def build_observed_event_from_mercy_turn(
    *,
    user_message: str,
    packet: CommunicationPacket,
    turn_index: int,
    session_id: str,
    provider: str,
    active_bindings_pre: list[Binding],
    staged_candidates: list[BindingCandidate],
) -> ObservedEvent:
    event_type = _event_type(packet, staged_candidates)
    affected_keys, binding_value, binding_values = _candidate_payload(staged_candidates)
    risk_flags = _risk_flags(packet)

    if event_type == "correction" and _privacy_shift_only(
        candidates=staged_candidates,
        active_bindings_pre=active_bindings_pre,
    ):
        if "privacy" not in risk_flags:
            risk_flags.append("privacy")

    if not affected_keys:
        family_key = f"packet:{packet.memory_family or packet.domain}"
        affected_keys = [family_key]

    confidence = 0.55
    if staged_candidates:
        confidence = max(float(c.confidence) for c in staged_candidates)
    else:
        confidence = max(0.35, min(0.95, 1.0 - (packet.ambiguity * 0.45)))

    evidence_span = user_message.strip()
    if packet.evidence_spans:
        evidence_span = " | ".join(packet.evidence_spans)

    return ObservedEvent.from_dict(
        {
            "event_id": f"mercy:{session_id}:{turn_index}",
            "event_type": event_type,
            "affected_keys": affected_keys,
            "evidence_span": evidence_span,
            "source_turns": [f"mercy_turn_{turn_index}"],
            "risk_flags": sorted(set(risk_flags)),
            "confidence": round(confidence, 6),
            "signal_bundle": _signal_bundle(packet),
            "axis": _packet_axis(packet),
            "binding_value": binding_value,
            "binding_values": binding_values,
        }
    )


def mercy_runtime_metadata(
    *,
    provider: str,
    turn_index: int,
    decision: str,
    packet: CommunicationPacket,
    staged_candidates: list[BindingCandidate],
) -> dict[str, Any]:
    return {
        "source": "mercy_server",
        "provider": provider,
        "turn_index": turn_index,
        "decision": decision,
        "dialogue_act": packet.dialogue_act,
        "domain": packet.domain,
        "memory_family": packet.memory_family,
        "correction_kind": packet.correction_kind,
        "staged_candidate_count": len(staged_candidates),
    }
