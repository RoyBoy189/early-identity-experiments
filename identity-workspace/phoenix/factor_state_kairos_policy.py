from __future__ import annotations

from typing import Any


KAIROS_RESIDUE_POLICY_SCHEMA_VERSION = "PKRP1"


def _normalize_requested_act(surround_context: dict[str, Any]) -> str:
    return str(surround_context.get("requested_act", "answer")).strip().lower()


def _normalize_event_type(surround_context: dict[str, Any]) -> str:
    return str(surround_context.get("event_type", "")).strip().lower()


def _normalize_risk_flags(surround_context: dict[str, Any]) -> set[str]:
    return {str(flag) for flag in list(surround_context.get("risk_flags", []))}


def _normalize_sds_regime(surround_context: dict[str, Any]) -> str:
    return str(surround_context.get("sds_regime", "STABLE")).strip().upper()


def apply_kairos_residue_policy(
    action_residue: dict[str, Any],
    surround_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    surround_context = dict(surround_context or {})
    requested_act = _normalize_requested_act(surround_context)
    event_type = _normalize_event_type(surround_context)
    risk_flags = _normalize_risk_flags(surround_context)
    sds_regime = _normalize_sds_regime(surround_context)

    base_action = str(action_residue.get("base_action_band", "HOLD_CLARIFY"))
    provisional_action = str(action_residue.get("provisional_action_band", base_action))
    guarded_action = str(action_residue.get("guarded_action_band", base_action))
    residue_band = str(action_residue.get("residue_band", "HIGH"))
    hold_families = [str(value) for value in list(action_residue.get("hold_families", []))]
    missing_authorities = [str(value) for value in list(action_residue.get("missing_authorities", []))]
    blocked_by_closure_ops = [str(value) for value in list(action_residue.get("blocked_by_closure_ops", []))]

    final_action = guarded_action
    policy_reason = "guarded_default"

    if requested_act == "withdraw":
        final_action = "ALLOW_WITHDRAW"
        policy_reason = "withdraw_terminal"
    elif blocked_by_closure_ops:
        final_action = "NEEDS_CHECK"
        policy_reason = "closure_op_denied"
    elif missing_authorities and requested_act in {"reopen", "revise"}:
        final_action = "NEEDS_CHECK"
        policy_reason = "missing_external_authority"
    elif provisional_action == "DEFER":
        if requested_act == "suspend":
            if sds_regime == "DEGENERATING" and not risk_flags:
                final_action = "DEFER"
                policy_reason = "degenerating_suspend_can_wait"
            elif hold_families == ["pressure_coherence"] and sds_regime == "DEGENERATING":
                final_action = "DEFER"
                policy_reason = "pure_pressure_defer"
            elif event_type == "novel_signal":
                final_action = "DEFER"
                policy_reason = "novel_signal_stage"
            else:
                final_action = "HOLD_CLARIFY"
                policy_reason = "suspend_needs_clarification"
        elif requested_act == "assert" and event_type == "novel_signal":
            final_action = "DEFER"
            policy_reason = "novel_signal_stage"
        else:
            final_action = guarded_action
            policy_reason = "non_suspend_defer_falls_back"
    elif provisional_action == "ALLOW_COMMIT":
        if residue_band == "LOW":
            final_action = "ALLOW_COMMIT"
            policy_reason = "low_residue_accept"
        elif requested_act == "assert" and residue_band == "MID" and not risk_flags:
            final_action = "ALLOW_COMMIT"
            policy_reason = "mid_residue_assert_accept"
        elif requested_act == "reopen" and not missing_authorities and not blocked_by_closure_ops:
            closure_op_results = dict(surround_context.get("closure_op_results", {}))
            if bool(dict(closure_op_results.get("verify_reopen", {})).get("granted")):
                final_action = "ALLOW_COMMIT"
                policy_reason = "verified_reopen_accept"
            else:
                final_action = guarded_action
                policy_reason = "reopen_without_verifier_grant"
        elif requested_act == "revise" and not missing_authorities and not blocked_by_closure_ops:
            closure_op_results = dict(surround_context.get("closure_op_results", {}))
            if bool(dict(closure_op_results.get("resolve_winner", {})).get("granted")):
                final_action = "ALLOW_COMMIT"
                policy_reason = "winner_resolved_accept"
            else:
                final_action = guarded_action
                policy_reason = "revise_without_winner_grant"
        else:
            final_action = guarded_action
            policy_reason = "residue_guard_kept"

    return {
        "schema_version": KAIROS_RESIDUE_POLICY_SCHEMA_VERSION,
        "base_action_band": base_action,
        "provisional_action_band": provisional_action,
        "guarded_action_band": guarded_action,
        "final_action_band": final_action,
        "policy_reason": policy_reason,
        "strengthened": final_action != provisional_action and final_action == guarded_action,
        "accepted_provisional": final_action == provisional_action,
    }
