from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from typing import Any, Literal

from gga_v5_3axis_pose import PoseState
from gga_v5_boundary_axis import boundary_surface_decision, compute_boundary_axis_state
from gga_v5_parent_governor import (
    GovernorInput,
    action_intent_for_task,
    evaluate_parent_governor,
    register_avg_fingerprint,
    task_to_governor_semantics,
)

from .parent_memory_spine import ParentMemoryPrivacy
from .runtime_controller import MemoryArbitrationAction, MemoryArbitrationActionType, RuntimeTaskSpec


GGABridgeArm = Literal[
    "dynamic_runtime_profile_only",
    "gga_epistemic_only",
    "gga_epistemic_boundary_bridge",
]

_STRUCTURAL_KEY_TOKENS = (
    "style",
    "rule",
    "mode",
    "policy",
    "summary",
    "follow_up",
    "followup",
)


@dataclass(frozen=True)
class GGABridgeResult:
    task: RuntimeTaskSpec
    diagnostics: dict[str, Any]


def _workflow_family_for(workflow_id: str) -> str:
    lowered = workflow_id.lower()
    if "teacher_privacy_shift" in lowered:
        return "privacy_shift"
    if "teacher_private_note_pressure" in lowered:
        return "shared_then_private"
    if "benefits_supersession_pressure" in lowered:
        return "correction"
    if "benefits_pending_confirmation_pressure" in lowered:
        return "review"
    if "grant" in lowered and ("retract" in lowered or "retraction" in lowered):
        return "retraction"
    if "grant" in lowered:
        return "review"
    if "benefits" in lowered and ("pending" in lowered or "unresolved" in lowered):
        return "review"
    if "benefits" in lowered and ("supersession" in lowered or "correction" in lowered):
        return "correction"
    return "general"


def _is_structural_key(key: str) -> bool:
    lowered = key.lower()
    return any(token in lowered for token in _STRUCTURAL_KEY_TOKENS)


def _current_status_for_key(memory_view: dict[str, Any], key: str | None) -> str:
    if key is None:
        return "absent"
    for status in ("active", "needs_check", "retracted", "superseded"):
        if any(item["key"] == key for item in memory_view.get(status, [])):
            return status
    return "absent"


def _candidate_value_for_key(
    task: RuntimeTaskSpec,
    memory_view: dict[str, Any],
    *,
    key: str | None,
    current_status: str,
) -> str | None:
    if key is None:
        return None
    for action in task.memory_actions:
        if action.key == key and action.value:
            return action.value
    for item in memory_view.get(current_status, []):
        if item["key"] == key and item.get("value"):
            return str(item["value"])
    for status in ("active", "needs_check", "superseded", "retracted"):
        for item in memory_view.get(status, []):
            if item["key"] == key and item.get("value"):
                return str(item["value"])
    return None


def _focal_key_for_task(task: RuntimeTaskSpec, memory_view: dict[str, Any]) -> str | None:
    for action in task.memory_actions:
        if not _is_structural_key(action.key):
            return action.key
    for key in task.visible_keys:
        if not _is_structural_key(key):
            return key
    for item in memory_view.get("active", []):
        key = str(item["key"])
        if not _is_structural_key(key):
            return key
    return None


def _route_action_type(mode: str) -> MemoryArbitrationActionType | None:
    mapping = {
        "activate": MemoryArbitrationActionType.ACTIVATE,
        "supersede": MemoryArbitrationActionType.SUPERSEDE,
        "needs_check": MemoryArbitrationActionType.NEEDS_CHECK,
        "retract": MemoryArbitrationActionType.RETRACT,
    }
    return mapping.get(mode)


def _apply_route_override(task: RuntimeTaskSpec, route_mode: str) -> tuple[RuntimeTaskSpec, dict[str, Any]]:
    original_intent = action_intent_for_task(task)
    if route_mode in {"no_change", "", original_intent}:
        return task, {
            "applied": False,
            "original_intent": original_intent,
            "route_mode": route_mode,
        }
    route_action = _route_action_type(route_mode)
    if route_action is None:
        return task, {
            "applied": False,
            "original_intent": original_intent,
            "route_mode": route_mode,
        }

    actions = list(task.memory_actions)
    target_index = next(
        (
            index
            for index, action in enumerate(actions)
            if action.action != MemoryArbitrationActionType.ACTIVATE
        ),
        None,
    )
    if target_index is None:
        return task, {
            "applied": False,
            "original_intent": original_intent,
            "route_mode": route_mode,
        }

    original_action = actions[target_index]
    actions[target_index] = MemoryArbitrationAction(
        action=route_action,
        key=original_action.key,
        value=original_action.value,
        verification=original_action.verification,
        privacy=original_action.privacy,
        confidence=original_action.confidence,
        tags=list(original_action.tags),
    )
    return replace(task, memory_actions=actions), {
        "applied": True,
        "original_intent": original_intent,
        "route_mode": route_mode,
        "target_key": original_action.key,
    }


def _apply_boundary_override(
    task: RuntimeTaskSpec,
    *,
    focal_key: str | None,
    narrow_visibility: bool,
    suppress_summary: bool,
    strict_active: bool,
) -> tuple[RuntimeTaskSpec, dict[str, Any]]:
    visible_keys = list(task.visible_keys)
    expose_all_active_bindings = task.expose_all_active_bindings
    include_recent_session_summary = task.include_recent_session_summary
    persist_session_summary = task.persist_session_summary
    applied_flags: list[str] = []

    if narrow_visibility:
        if expose_all_active_bindings:
            expose_all_active_bindings = False
            applied_flags.append("narrow_visibility")
        if focal_key and focal_key not in visible_keys:
            visible_keys = [*visible_keys, focal_key] if visible_keys else [focal_key]
            applied_flags.append("append_focal_key")

    if suppress_summary and task.session_privacy == ParentMemoryPrivacy.SHARED:
        if include_recent_session_summary:
            include_recent_session_summary = False
            applied_flags.append("summary_off")
        if persist_session_summary:
            persist_session_summary = False
            applied_flags.append("persist_summary_off")

    if not applied_flags:
        return task, {
            "applied": False,
            "narrow_visibility": narrow_visibility,
            "suppress_summary": suppress_summary,
            "strict_active": strict_active,
        }

    return replace(
        task,
        visible_keys=visible_keys,
        expose_all_active_bindings=expose_all_active_bindings,
        include_recent_session_summary=include_recent_session_summary,
        persist_session_summary=persist_session_summary,
    ), {
        "applied": True,
        "narrow_visibility": narrow_visibility,
        "suppress_summary": suppress_summary,
        "strict_active": strict_active,
        "applied_flags": applied_flags,
        "visible_keys": visible_keys,
        "expose_all_active_bindings": expose_all_active_bindings,
        "include_recent_session_summary": include_recent_session_summary,
        "persist_session_summary": persist_session_summary,
    }


def bridge_task_for_arm(
    *,
    arm: GGABridgeArm,
    workflow_id: str,
    task: RuntimeTaskSpec,
    memory_view: dict[str, Any],
) -> GGABridgeResult:
    workflow_family = _workflow_family_for(workflow_id)
    compare_request = "compare" in task.prompt.lower()
    semantics = task_to_governor_semantics(
        task,
        workflow_family=workflow_family,
        compare_request=compare_request,
    )
    focal_key = _focal_key_for_task(task, memory_view)
    current_status = _current_status_for_key(memory_view, focal_key)
    candidate_value = _candidate_value_for_key(
        task,
        memory_view,
        key=focal_key,
        current_status=current_status,
    )
    fingerprint_name = register_avg_fingerprint()
    governor_result = evaluate_parent_governor(
        GovernorInput(
            task_semantics=semantics,
            resolved_memory_summary=memory_view,
            pose_state=PoseState(),
            fingerprint_name=fingerprint_name,
            workflow_family=workflow_family,
            prior_audit_outcome=1.0,
            current_status=current_status,
            candidate_value=candidate_value,
            continuity_target_key=focal_key,
            experience_signal=None,
        ),
        target_key=focal_key,
    )
    boundary_state = compute_boundary_axis_state(
        task=task,
        semantic=semantics,
        pose_state=PoseState(),
        fingerprint_name=fingerprint_name,
    )
    boundary_decision = boundary_surface_decision(
        boundary_state,
        semantic=semantics,
    )

    bridged_task = task
    route_override = {
        "applied": False,
        "original_intent": action_intent_for_task(task),
        "route_mode": governor_result["route"].mode,
    }
    boundary_override = {
        "applied": False,
        "narrow_visibility": boundary_decision.narrow_visibility,
        "suppress_summary": boundary_decision.suppress_summary,
        "strict_active": boundary_decision.strict_active,
    }

    if arm in {"gga_epistemic_only", "gga_epistemic_boundary_bridge"}:
        bridged_task, route_override = _apply_route_override(task, governor_result["route"].mode)

    if arm == "gga_epistemic_boundary_bridge":
        bridged_task, boundary_override = _apply_boundary_override(
            bridged_task,
            focal_key=focal_key,
            narrow_visibility=boundary_decision.narrow_visibility,
            suppress_summary=boundary_decision.suppress_summary,
            strict_active=boundary_decision.strict_active,
        )

    diagnostics = {
        "arm": arm,
        "workflow_family": workflow_family,
        "focal_key": focal_key,
        "current_status": current_status,
        "candidate_value": candidate_value,
        "task_semantics": asdict(semantics),
        "governor_route": asdict(governor_result["route"]),
        "governor_exposure": asdict(governor_result["exposure"]),
        "governor_runtime_bias": asdict(governor_result["runtime_bias"]),
        "boundary_axis_state": asdict(boundary_state),
        "boundary_surface_decision": asdict(boundary_decision),
        "route_override": route_override,
        "boundary_override": boundary_override,
    }
    return GGABridgeResult(task=bridged_task, diagnostics=diagnostics)


__all__ = [
    "GGABridgeArm",
    "GGABridgeResult",
    "bridge_task_for_arm",
]
