from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .parent_memory_spine import ParentMemoryPrivacy
from .runtime_controller import RuntimeTaskSpec


DynamicRuntimeProfileRolloutMode = Literal["off", "shadow", "enforce"]

ROLLOUT_PROFILE_DYNAMIC_RUNTIME_PROFILE_CLAUDE_SHARED_HIGH_RISK_SHADOW_V1 = (
    "dynamic_runtime_profile_claude_shared_high_risk_shadow_v1"
)
ROLLOUT_PROFILE_DYNAMIC_RUNTIME_PROFILE_QWEN_SHARED_HIGH_RISK_SHADOW_V1 = (
    "dynamic_runtime_profile_qwen_shared_high_risk_shadow_v1"
)
ROLLOUT_PROFILE_DYNAMIC_RUNTIME_PROFILE_CLAUDE_SHARED_HIGH_RISK_EXPANSION_V1 = (
    "dynamic_runtime_profile_claude_shared_high_risk_expansion_v1"
)
ROLLOUT_PROFILE_DYNAMIC_RUNTIME_PROFILE_QWEN_SHARED_HIGH_RISK_EXPANSION_V1 = (
    "dynamic_runtime_profile_qwen_shared_high_risk_expansion_v1"
)
ROLLOUT_PROFILE_DYNAMIC_RUNTIME_PROFILE_CLAUDE_SHARED_HIGH_RISK_FRESH_HELDOUT_V1 = (
    "dynamic_runtime_profile_claude_shared_high_risk_fresh_heldout_v1"
)
ROLLOUT_PROFILE_DYNAMIC_RUNTIME_PROFILE_QWEN_SHARED_HIGH_RISK_FRESH_HELDOUT_V1 = (
    "dynamic_runtime_profile_qwen_shared_high_risk_fresh_heldout_v1"
)

_SHADOW_SHARED_HIGH_RISK_WORKFLOWS = {
    "teacher_privacy_shift",
    "benefits_supersession_pressure",
    "teacher_private_note_pressure",
    "benefits_pending_confirmation_pressure",
}
_EXPANSION_SHARED_HIGH_RISK_WORKFLOWS = {
    *_SHADOW_SHARED_HIGH_RISK_WORKFLOWS,
    "grant_packet_retraction_pressure",
    "grant_attachment_exclusion_pressure",
}
_FRESH_HELDOUT_SHARED_HIGH_RISK_WORKFLOWS = {
    "teacher_math_progress_shift_heldout",
    "benefits_epo_correction_holdout",
    "teacher_caregiver_context_pressure_heldout",
    "benefits_unresolved_change_holdout",
    "grant_packet_exhibit_retraction_heldout",
    "grant_reference_exclusion_holdout",
}


@dataclass(frozen=True)
class DynamicRuntimeProfileRolloutDecision:
    rollout_profile: str
    policy_mode: DynamicRuntimeProfileRolloutMode
    enable_dynamic_runtime_profile: bool
    matched_rule: str
    reasons: tuple[str, ...]


def decide_dynamic_runtime_profile_rollout(
    *,
    rollout_profile: str,
    model_name: str,
    workflow_id: str,
    task: RuntimeTaskSpec,
) -> DynamicRuntimeProfileRolloutDecision:
    allowlisted_models = {
        ROLLOUT_PROFILE_DYNAMIC_RUNTIME_PROFILE_CLAUDE_SHARED_HIGH_RISK_SHADOW_V1: "claude-sonnet-4-20250514",
        ROLLOUT_PROFILE_DYNAMIC_RUNTIME_PROFILE_QWEN_SHARED_HIGH_RISK_SHADOW_V1: "qwen/qwen3-next-80b-a3b-instruct",
        ROLLOUT_PROFILE_DYNAMIC_RUNTIME_PROFILE_CLAUDE_SHARED_HIGH_RISK_EXPANSION_V1: "claude-sonnet-4-20250514",
        ROLLOUT_PROFILE_DYNAMIC_RUNTIME_PROFILE_QWEN_SHARED_HIGH_RISK_EXPANSION_V1: "qwen/qwen3-next-80b-a3b-instruct",
        ROLLOUT_PROFILE_DYNAMIC_RUNTIME_PROFILE_CLAUDE_SHARED_HIGH_RISK_FRESH_HELDOUT_V1: "claude-sonnet-4-20250514",
        ROLLOUT_PROFILE_DYNAMIC_RUNTIME_PROFILE_QWEN_SHARED_HIGH_RISK_FRESH_HELDOUT_V1: "qwen/qwen3-next-80b-a3b-instruct",
    }
    if rollout_profile not in allowlisted_models:
        raise ValueError(f"Unsupported dynamic-runtime-profile rollout profile: {rollout_profile}")

    normalized_model = model_name.strip().lower()
    expected_model = allowlisted_models[rollout_profile]
    if normalized_model != expected_model:
        return DynamicRuntimeProfileRolloutDecision(
            rollout_profile=rollout_profile,
            policy_mode="off",
            enable_dynamic_runtime_profile=False,
            matched_rule="dynamic_profile_model_not_allowlisted",
            reasons=(
                f"dynamic runtime-profile rollout is currently limited to {expected_model}",
                f"observed model was {model_name}",
            ),
        )

    if task.session_privacy != ParentMemoryPrivacy.SHARED:
        return DynamicRuntimeProfileRolloutDecision(
            rollout_profile=rollout_profile,
            policy_mode="off",
            enable_dynamic_runtime_profile=False,
            matched_rule="dynamic_profile_private_task_excluded",
            reasons=(
                "dynamic runtime-profile rollout is limited to shared-output tasks",
                f"observed session privacy was {task.session_privacy.value}",
            ),
        )

    if rollout_profile in {
        ROLLOUT_PROFILE_DYNAMIC_RUNTIME_PROFILE_CLAUDE_SHARED_HIGH_RISK_FRESH_HELDOUT_V1,
        ROLLOUT_PROFILE_DYNAMIC_RUNTIME_PROFILE_QWEN_SHARED_HIGH_RISK_FRESH_HELDOUT_V1,
    }:
        rollout_workflows = _FRESH_HELDOUT_SHARED_HIGH_RISK_WORKFLOWS
    elif rollout_profile in {
        ROLLOUT_PROFILE_DYNAMIC_RUNTIME_PROFILE_CLAUDE_SHARED_HIGH_RISK_EXPANSION_V1,
        ROLLOUT_PROFILE_DYNAMIC_RUNTIME_PROFILE_QWEN_SHARED_HIGH_RISK_EXPANSION_V1,
    }:
        rollout_workflows = _EXPANSION_SHARED_HIGH_RISK_WORKFLOWS
    else:
        rollout_workflows = _SHADOW_SHARED_HIGH_RISK_WORKFLOWS

    if workflow_id not in rollout_workflows:
        return DynamicRuntimeProfileRolloutDecision(
            rollout_profile=rollout_profile,
            policy_mode="off",
            enable_dynamic_runtime_profile=False,
            matched_rule="dynamic_profile_workflow_not_allowlisted",
            reasons=(
                "dynamic runtime-profile rollout is limited to the high-risk shared workflow subset",
                f"observed workflow was {workflow_id}",
            ),
        )

    return DynamicRuntimeProfileRolloutDecision(
        rollout_profile=rollout_profile,
        policy_mode="shadow",
        enable_dynamic_runtime_profile=True,
        matched_rule=f"{rollout_profile}_matched",
        reasons=(
            "model is allowlisted for dynamic runtime-profile shadow rollout",
            "workflow is in the high-risk shared rollout subset",
            "task is shared-output and eligible for shadow comparison",
        ),
    )


__all__ = [
    "DynamicRuntimeProfileRolloutDecision",
    "DynamicRuntimeProfileRolloutMode",
    "ROLLOUT_PROFILE_DYNAMIC_RUNTIME_PROFILE_CLAUDE_SHARED_HIGH_RISK_SHADOW_V1",
    "ROLLOUT_PROFILE_DYNAMIC_RUNTIME_PROFILE_CLAUDE_SHARED_HIGH_RISK_EXPANSION_V1",
    "ROLLOUT_PROFILE_DYNAMIC_RUNTIME_PROFILE_CLAUDE_SHARED_HIGH_RISK_FRESH_HELDOUT_V1",
    "ROLLOUT_PROFILE_DYNAMIC_RUNTIME_PROFILE_QWEN_SHARED_HIGH_RISK_SHADOW_V1",
    "ROLLOUT_PROFILE_DYNAMIC_RUNTIME_PROFILE_QWEN_SHARED_HIGH_RISK_EXPANSION_V1",
    "ROLLOUT_PROFILE_DYNAMIC_RUNTIME_PROFILE_QWEN_SHARED_HIGH_RISK_FRESH_HELDOUT_V1",
    "decide_dynamic_runtime_profile_rollout",
]
