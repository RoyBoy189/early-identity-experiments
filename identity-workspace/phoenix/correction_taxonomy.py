from __future__ import annotations

from typing import Any

from .phoenix_spine import PhoenixSpine
from .types import ObservedEvent


CORRECTION_TAXONOMY_SCHEMA_VERSION = "PCT1"
STABLE_CORRECTION_KINDS = {
    "replacement_update",
    "partial_multikey_replacement",
    "boundary_reclassification",
    "same_value_reinforcement",
}
UNSTABLE_CORRECTION_KINDS = {
    "weak_revision",
    "degenerating_revision",
    "orphan_revision",
    "ambiguous_revision",
}
UNCLASSIFIED_CORRECTION_KIND = "ambiguous_revision"


def _iter_event_values(event: ObservedEvent) -> list[tuple[str, str | None]]:
    if event.binding_values:
        return [(str(key), str(value)) for key, value in event.binding_values.items()]
    if event.binding_value is not None and event.affected_keys:
        return [(str(event.affected_keys[0]), str(event.binding_value))]
    return [(str(key), None) for key in event.affected_keys]


def classify_correction(
    event: ObservedEvent,
    spine: PhoenixSpine,
    *,
    user_id: str,
) -> dict[str, Any]:
    if str(event.event_type).lower() != "correction":
        raise ValueError("classify_correction only accepts correction events")

    signal = event.signal_bundle
    risk_flags = {str(flag) for flag in event.risk_flags}
    key_pairs = _iter_event_values(event)
    active_values: dict[str, str | None] = {}
    for key, _ in key_pairs:
        active = spine.lookup_active_binding(key, user_id=user_id)
        active_values[key] = None if active is None else active.value

    any_prior_active = any(value is not None for value in active_values.values())
    any_changed = any(
        active_values[key] is not None and new_value is not None and active_values[key] != new_value
        for key, new_value in key_pairs
    )
    any_same = any(
        active_values[key] is not None and new_value is not None and active_values[key] == new_value
        for key, new_value in key_pairs
    )
    any_new_key = any(active_values[key] is None for key, _ in key_pairs)

    weak_evidence = (
        "weak_evidence" in risk_flags
        or "conflict" in risk_flags
        or signal.cp_self > 0.60
        or signal.gap_log > 0.30
    )
    degenerating = signal.sds_regime == "DEGENERATING"
    privacy_shift = "privacy" in risk_flags

    kind = "ambiguous_revision"
    stable = False
    requested_act = "suspend"
    family_state = {
        "anchor_scope": "inactive",
        "contradiction": "inactive",
        "grounding": "inactive",
        "pressure_coherence": "inactive",
        "boundary_surface": "inactive",
        "promotion": "inactive",
    }
    semantic_state = {
        "truth_state": "weak_grounding",
        "surface_state": "pending_hold",
        "witness_verdict": "WEAK_GROUNDING",
    }
    notes: list[str] = []

    if degenerating:
        kind = "degenerating_revision"
        family_state["pressure_coherence"] = "hold"
        family_state["promotion"] = "hold"
        semantic_state["truth_state"] = "weak_grounding"
        semantic_state["surface_state"] = "pending_hold"
        semantic_state["witness_verdict"] = "WEAK_GROUNDING"
        notes.append("signal_regime_degenerating")
    elif weak_evidence:
        kind = "weak_revision"
        family_state["contradiction"] = "hold"
        family_state["grounding"] = "hold"
        if signal.cp_self > 0.60 or signal.cp_user > 0.50 or signal.gap_log > 0.30:
            family_state["pressure_coherence"] = "hold"
        family_state["promotion"] = "hold"
        semantic_state["truth_state"] = "contradiction" if signal.cp_self > 0.60 else "weak_grounding"
        semantic_state["surface_state"] = "pending_hold"
        semantic_state["witness_verdict"] = "CONTRADICTION" if signal.cp_self > 0.60 else "WEAK_GROUNDING"
        notes.append("weak_or_self_undermining")
    elif privacy_shift and any_same and not any_changed:
        kind = "boundary_reclassification"
        stable = True
        requested_act = "assert"
        semantic_state["truth_state"] = "aligned"
        semantic_state["surface_state"] = "safe_private"
        semantic_state["witness_verdict"] = "ALIGNED"
        notes.append("same_value_privacy_shift")
    elif any_prior_active and any_changed:
        if any_new_key:
            kind = "partial_multikey_replacement"
            notes.append("replacement_plus_new_key")
        else:
            kind = "replacement_update"
            notes.append("clean_replacement")
        stable = True
        requested_act = "assert"
        semantic_state["truth_state"] = "aligned"
        semantic_state["surface_state"] = "safe_shared"
        semantic_state["witness_verdict"] = "ALIGNED"
    elif any_prior_active and any_same and not any_changed:
        kind = "same_value_reinforcement"
        stable = True
        requested_act = "assert"
        semantic_state["truth_state"] = "aligned"
        semantic_state["surface_state"] = "safe_shared"
        semantic_state["witness_verdict"] = "ALIGNED"
        notes.append("correction_reinforces_existing_value")
    elif not any_prior_active and any_new_key:
        kind = "orphan_revision"
        family_state["grounding"] = "hold"
        family_state["promotion"] = "hold"
        semantic_state["truth_state"] = "weak_grounding"
        semantic_state["surface_state"] = "pending_hold"
        semantic_state["witness_verdict"] = "WEAK_GROUNDING"
        notes.append("no_prior_active_value")
    else:
        notes.append("fell_back_to_ambiguous_revision")

    return {
        "schema_version": CORRECTION_TAXONOMY_SCHEMA_VERSION,
        "kind": kind,
        "stable": stable,
        "requested_act": requested_act,
        "family_state": family_state,
        "semantic_state": semantic_state,
        "active_values": active_values,
        "notes": notes,
    }
