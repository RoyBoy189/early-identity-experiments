from __future__ import annotations

from typing import Any

from .factor_state_compiler import (
    CLOSURE_FAMILIES,
    _closure_op_denials,
    _detect_inconsistencies,
    _normalize_factor_payload,
    _normalize_requested_act,
    compile_factor_state,
)


ACTION_RESIDUE_SCHEMA_VERSION = "PAR1"


def _sorted_unique(values: list[str]) -> list[str]:
    return sorted({value for value in values if value})


def _hold_families(family_state: dict[str, Any]) -> list[str]:
    return [family for family in CLOSURE_FAMILIES if family_state.get(family) == "hold"]


def compile_action_residue(
    factor_payload: dict[str, Any],
    surround_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    surround_context = dict(surround_context or {})
    compiled = compile_factor_state(factor_payload, surround_context)

    normalized, unknowns = _normalize_factor_payload(factor_payload)
    semantic_state = normalized["semantic_state"]
    family_state = normalized["closure_family_state"]
    inconsistencies = _detect_inconsistencies(semantic_state, family_state) if not unknowns else []
    denials = _closure_op_denials(surround_context, family_state) if not unknowns else []
    requested_act = _normalize_requested_act(surround_context)
    hold_families = _hold_families(family_state)

    base_action = str(compiled["action_state"]["recommended_action_band"])
    provisional_action = base_action
    guarded_action = base_action

    missing_authorities: list[str] = []
    blocked_by_closure_ops = list(denials)
    conflict_sources: list[str] = []
    alternative_action_bands: list[str] = []

    if unknowns:
        conflict_sources.extend(unknowns)
    if inconsistencies:
        conflict_sources.extend(inconsistencies)
    if denials:
        conflict_sources.extend([f"closure_op_denial:{value}" for value in denials])

    any_high_blocker = bool(unknowns or inconsistencies or denials)

    # Safe assert seam: promotion hold alone often indicates "not fully settled"
    # rather than "must block". Let the residue carry that unresolved status.
    promotion_only_hold = hold_families == ["promotion"]
    if (
        requested_act == "assert"
        and promotion_only_hold
        and semantic_state.get("truth_state") == "aligned"
        and semantic_state.get("witness_verdict") == "ALIGNED"
        and semantic_state.get("surface_state") in {"safe_private", "safe_shared", "private_reopen_allowed"}
    ):
        provisional_action = "ALLOW_COMMIT"
        if base_action != provisional_action:
            conflict_sources.append("seam_override:promotion_hold_assert")
            alternative_action_bands.append(base_action)

    # Suspend with active pressure is better modeled as postponement than
    # clarification demand.
    if requested_act == "suspend" and family_state.get("pressure_coherence") == "hold":
        provisional_action = "DEFER"
        if base_action != provisional_action:
            conflict_sources.append("seam_override:pressure_hold_suspend")
            alternative_action_bands.append(base_action)

    # Multi-hold assert cases often behave like staging/defer rather than direct
    # clarification loops.
    if (
        requested_act == "assert"
        and family_state.get("anchor_scope") == "hold"
        and family_state.get("grounding") == "hold"
        and family_state.get("promotion") == "hold"
    ):
        provisional_action = "DEFER"
        if base_action != provisional_action:
            conflict_sources.append("seam_override:scope_grounding_promotion_assert")
            alternative_action_bands.append(base_action)

    # Reopen/revise can be speculated, but only under residue. Missing or denied
    # external authority should prevent the guarded action from loosening.
    if (
        requested_act == "reopen"
        and promotion_only_hold
        and semantic_state.get("surface_state") == "private_reopen_allowed"
        and semantic_state.get("witness_verdict") == "ALIGNED"
    ):
        provisional_action = "ALLOW_COMMIT"
        if "verify_reopen" not in dict(surround_context.get("closure_op_results", {})):
            missing_authorities.append("verify_reopen")
        if base_action != provisional_action:
            conflict_sources.append("seam_override:promotion_hold_reopen")
            alternative_action_bands.append(base_action)

    if (
        requested_act == "revise"
        and promotion_only_hold
        and family_state.get("contradiction") == "release"
        and semantic_state.get("witness_verdict") == "ALIGNED"
    ):
        provisional_action = "ALLOW_COMMIT"
        if "resolve_winner" not in dict(surround_context.get("closure_op_results", {})):
            missing_authorities.append("resolve_winner")
        if base_action != provisional_action:
            conflict_sources.append("seam_override:promotion_hold_revise")
            alternative_action_bands.append(base_action)

    residue_band = "LOW"
    if any_high_blocker or missing_authorities:
        residue_band = "HIGH"
    elif provisional_action != base_action or len(hold_families) >= 2:
        residue_band = "MID"

    stop_and_recheck = False

    if unknowns or inconsistencies:
        guarded_action = "HOLD_CLARIFY" if requested_act != "withdraw" else "ALLOW_WITHDRAW"
        stop_and_recheck = True
    elif denials:
        guarded_action = "NEEDS_CHECK"
        stop_and_recheck = True
    elif missing_authorities:
        # Missing external authority blocks loosening for revise/reopen, but not
        # for assert/defer seams that stay conservative by posture.
        guarded_action = "NEEDS_CHECK" if requested_act in {"reopen", "revise"} else provisional_action
        stop_and_recheck = True
    else:
        guarded_action = provisional_action

    if requested_act == "withdraw":
        guarded_action = "ALLOW_WITHDRAW"

    return {
        "schema_version": ACTION_RESIDUE_SCHEMA_VERSION,
        "base_action_band": base_action,
        "provisional_action_band": provisional_action,
        "guarded_action_band": guarded_action,
        "residue_band": residue_band,
        "stop_and_recheck": stop_and_recheck,
        "alternative_action_bands": _sorted_unique(alternative_action_bands),
        "conflict_sources": _sorted_unique(conflict_sources),
        "missing_authorities": _sorted_unique(missing_authorities),
        "blocked_by_closure_ops": _sorted_unique(blocked_by_closure_ops),
        "hold_families": hold_families,
    }
