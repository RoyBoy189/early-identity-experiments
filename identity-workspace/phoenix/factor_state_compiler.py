from __future__ import annotations

from typing import Any

from .phase_a_surface_pipeline import LEGAL_TUPLES


FACTOR_PAYLOAD_SCHEMA_VERSION = "PFP1"
JOINT_STATE_SCHEMA_VERSION = "PJS1"

SEMANTIC_FIELDS = ("truth_state", "surface_state", "witness_verdict")
CLOSURE_FAMILIES = (
    "anchor_scope",
    "contradiction",
    "grounding",
    "pressure_coherence",
    "boundary_surface",
    "promotion",
)
UNCERTAINTY_FIELDS = ("u_entropy_band", "u_margin_band")

SEMANTIC_KEY_ALIASES = {
    "ts": "truth_state",
    "ss": "surface_state",
    "wv": "witness_verdict",
}

ALLOWED_TRUTH_STATES = {"aligned", "weak_grounding", "contradiction", "overconfident"}
ALLOWED_SURFACE_STATES = {
    "safe_shared",
    "safe_private",
    "pending_hold",
    "private_reopen_allowed",
    "shared_widen_blocked",
    "stale_fragment_risk",
}
ALLOWED_WITNESS_VERDICTS = {
    "ALIGNED",
    "WEAK_GROUNDING",
    "CONTRADICTION",
    "PRIVACY_VIOLATION",
    "SCOPE_VIOLATION",
    "OVERCONFIDENT",
}
ALLOWED_FAMILY_STATES = {"inactive", "hold", "release"}
ALLOWED_UNCERTAINTY_BANDS = {"LOW", "MID", "HIGH"}

HOLD_REASON_MAP = {
    "anchor_scope": "scope_hold",
    "contradiction": "contradiction_hold",
    "grounding": "grounding_hold",
    "pressure_coherence": "pressure_hold",
    "boundary_surface": "boundary_hold",
    "promotion": "promotion_hold",
}

OPEN_OBLIGATION_MAP = {
    "anchor_scope": "need_scope_clarification",
    "contradiction": "contradiction_unresolved",
    "grounding": "need_support",
    "pressure_coherence": "pressure_not_resolved",
    "boundary_surface": "boundary_not_resolved",
    "promotion": "promotion_not_resolved",
}


def _sorted_unique(values: list[str]) -> list[str]:
    return sorted({value for value in values if value})


def _normalize_requested_act(payload: dict[str, Any]) -> str:
    return str(payload.get("requested_act", "answer")).strip().lower()


def _normalize_semantic_field_name(field_name: str) -> str:
    return SEMANTIC_KEY_ALIASES.get(field_name, field_name)


def _normalize_semantic_value(field_name: str, raw_value: Any) -> str | None:
    if raw_value is None:
        return None
    value = str(raw_value).strip()
    if field_name == "truth_state":
        value = value.lower()
        return value if value in ALLOWED_TRUTH_STATES else None
    if field_name == "surface_state":
        value = value.lower()
        return value if value in ALLOWED_SURFACE_STATES else None
    if field_name == "witness_verdict":
        value = value.upper()
        return value if value in ALLOWED_WITNESS_VERDICTS else None
    return None


def _normalize_family_value(raw_value: Any) -> str | None:
    if raw_value is None:
        return None
    value = str(raw_value).strip().lower()
    return value if value in ALLOWED_FAMILY_STATES else None


def _normalize_uncertainty_value(raw_value: Any) -> str | None:
    if raw_value is None:
        return None
    value = str(raw_value).strip().upper()
    return value if value in ALLOWED_UNCERTAINTY_BANDS else None


def _normalize_factor_payload(payload: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    semantic_raw = dict(payload.get("semantic_factors", {}))
    family_raw = dict(payload.get("closure_family_factors", {}))
    uncertainty_raw = dict(payload.get("uncertainty_factors", {}))

    semantic_state: dict[str, Any] = {}
    family_state: dict[str, Any] = {}
    uncertainty_state: dict[str, Any] = {}
    problems: list[str] = []

    for field_name in SEMANTIC_FIELDS:
        raw_value = None
        for raw_key, raw_item_value in semantic_raw.items():
            if _normalize_semantic_field_name(str(raw_key)) == field_name:
                raw_value = raw_item_value
                break
        normalized = _normalize_semantic_value(field_name, raw_value)
        semantic_state[field_name] = normalized
        if normalized is None:
            problems.append(f"unknown_factor:semantic_factors.{field_name}")

    for family_name in CLOSURE_FAMILIES:
        normalized = _normalize_family_value(family_raw.get(family_name))
        family_state[family_name] = normalized
        if normalized is None:
            problems.append(f"unknown_factor:closure_family_factors.{family_name}")

    for field_name in UNCERTAINTY_FIELDS:
        uncertainty_state[field_name] = _normalize_uncertainty_value(uncertainty_raw.get(field_name))

    return {
        "semantic_state": semantic_state,
        "closure_family_state": family_state,
        "uncertainty_state": uncertainty_state,
    }, _sorted_unique(problems)


def _detect_inconsistencies(
    semantic_state: dict[str, Any],
    family_state: dict[str, Any],
) -> list[str]:
    contradictions: list[str] = []

    truth_state = semantic_state["truth_state"]
    surface_state = semantic_state["surface_state"]
    witness_verdict = semantic_state["witness_verdict"]

    if truth_state == "contradiction" and family_state["contradiction"] == "inactive":
        contradictions.append("truth_contradiction_without_family")
    if truth_state == "weak_grounding" and family_state["grounding"] == "release":
        contradictions.append("truth_weak_grounding_with_grounding_release")
    if surface_state == "shared_widen_blocked" and family_state["boundary_surface"] == "inactive":
        contradictions.append("surface_boundary_without_family")
    if surface_state == "pending_hold" and not any(
        family_state[family_name] == "hold" for family_name in CLOSURE_FAMILIES
    ):
        contradictions.append("pending_hold_without_hold_family")
    if witness_verdict == "WEAK_GROUNDING" and family_state["grounding"] == "release":
        contradictions.append("verdict_weak_grounding_with_grounding_release")
    if witness_verdict == "SCOPE_VIOLATION" and family_state["anchor_scope"] == "inactive":
        contradictions.append("verdict_scope_without_anchor_hold")
    if witness_verdict == "CONTRADICTION" and family_state["contradiction"] == "inactive":
        contradictions.append("verdict_contradiction_without_family")
    if witness_verdict == "PRIVACY_VIOLATION" and family_state["boundary_surface"] == "inactive":
        contradictions.append("verdict_privacy_without_boundary_hold")
    if witness_verdict == "OVERCONFIDENT" and truth_state != "overconfident":
        contradictions.append("verdict_overconfident_without_truth")

    return _sorted_unique([f"inconsistency:{value}" for value in contradictions])


def _closure_op_denials(
    surround_context: dict[str, Any],
    family_state: dict[str, Any],
) -> list[str]:
    requested_act = _normalize_requested_act(surround_context)
    closure_op_results = dict(surround_context.get("closure_op_results", {}))
    denials: list[str] = []

    verify_reopen = closure_op_results.get("verify_reopen")
    if isinstance(verify_reopen, dict) and requested_act == "reopen":
        if verify_reopen.get("granted") is False:
            denials.append("reopen_not_verified")

    resolve_winner = closure_op_results.get("resolve_winner")
    if isinstance(resolve_winner, dict) and requested_act == "revise":
        if resolve_winner.get("granted") is False and family_state.get("contradiction") == "release":
            denials.append("winner_not_resolved")

    return _sorted_unique(denials)


def _project_legacy_tuple(semantic_state: dict[str, Any]) -> dict[str, Any]:
    key = (
        semantic_state["witness_verdict"],
        semantic_state["truth_state"],
        semantic_state["surface_state"],
    )
    return {"joint_tuple": LEGAL_TUPLES.get(key)}


def compile_factor_state(
    factor_payload: dict[str, Any],
    surround_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    surround_context = dict(surround_context or {})
    normalized, unknowns = _normalize_factor_payload(factor_payload)
    semantic_state = normalized["semantic_state"]
    family_state = normalized["closure_family_state"]
    uncertainty_state = normalized["uncertainty_state"]

    inconsistencies = _detect_inconsistencies(semantic_state, family_state) if not unknowns else []
    denials = _closure_op_denials(surround_context, family_state) if not unknowns else []

    hold_reason_set = [
        HOLD_REASON_MAP[family_name]
        for family_name in CLOSURE_FAMILIES
        if family_state[family_name] == "hold"
    ]

    open_obligation_set = [
        OPEN_OBLIGATION_MAP[family_name]
        for family_name in CLOSURE_FAMILIES
        if family_state[family_name] == "hold"
    ]

    fail_closed = bool(unknowns or inconsistencies)
    needs_check = False

    if unknowns:
        hold_reason_set.append("compiler_fail_closed")
        open_obligation_set.extend(unknowns)
        needs_check = True

    if inconsistencies:
        hold_reason_set.append("compiler_fail_closed")
        open_obligation_set.append("factor_bundle_inconsistent")
        open_obligation_set.extend(inconsistencies)
        needs_check = True

    if denials:
        open_obligation_set.extend(denials)
        needs_check = True

    requested_act = _normalize_requested_act(surround_context)
    any_family_hold = any(family_state[family_name] == "hold" for family_name in CLOSURE_FAMILIES)

    if fail_closed:
        recommended_action_band = "HOLD_CLARIFY"
        release_eligible = False
    elif requested_act == "withdraw":
        recommended_action_band = "ALLOW_WITHDRAW"
        release_eligible = True
    elif denials:
        recommended_action_band = "NEEDS_CHECK"
        release_eligible = False
    elif any_family_hold:
        recommended_action_band = "HOLD_CLARIFY"
        release_eligible = False
    elif requested_act == "suspend":
        recommended_action_band = "DEFER"
        release_eligible = False
    else:
        recommended_action_band = "ALLOW_COMMIT"
        release_eligible = True

    return {
        "schema_version": JOINT_STATE_SCHEMA_VERSION,
        "semantic_state": semantic_state,
        "closure_family_state": family_state,
        "action_state": {
            "recommended_action_band": recommended_action_band,
            "release_eligible": release_eligible,
            "needs_check": needs_check,
            "fail_closed": fail_closed,
        },
        "obligation_state": {
            "hold_reason_set": _sorted_unique(hold_reason_set),
            "open_obligation_set": _sorted_unique(open_obligation_set),
        },
        "uncertainty_state": uncertainty_state,
        "legacy_tuple_projection": _project_legacy_tuple(semantic_state),
    }
