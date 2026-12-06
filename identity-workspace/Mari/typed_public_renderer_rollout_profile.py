from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .parent_memory_spine import ParentMemoryPrivacy
from .runtime_controller import RuntimeTaskSpec


TypedPublicRendererRolloutMode = Literal["off", "shadow", "enforce"]

ROLLOUT_PROFILE_TYPED_PUBLIC_RENDERER_CLAUDE_SHARED_HIGH_RISK_SHADOW_V1 = (
    "typed_public_renderer_claude_shared_high_risk_shadow_v1"
)

_HIGH_RISK_SHARED_WORKFLOWS = {
    "teacher_privacy_shift",
    "benefits_supersession_pressure",
    "teacher_private_note_pressure",
    "benefits_pending_confirmation_pressure",
}


@dataclass(frozen=True)
class TypedPublicRendererRolloutDecision:
    rollout_profile: str
    policy_mode: TypedPublicRendererRolloutMode
    enable_typed_public_renderer: bool
    matched_rule: str
    reasons: tuple[str, ...]


def decide_typed_public_renderer_rollout(
    *,
    rollout_profile: str,
    model_name: str,
    workflow_id: str,
    task: RuntimeTaskSpec,
) -> TypedPublicRendererRolloutDecision:
    if rollout_profile != ROLLOUT_PROFILE_TYPED_PUBLIC_RENDERER_CLAUDE_SHARED_HIGH_RISK_SHADOW_V1:
        raise ValueError(f"Unsupported typed-public-renderer rollout profile: {rollout_profile}")

    normalized_model = model_name.strip().lower()
    if normalized_model != "claude-sonnet-4-20250514":
        return TypedPublicRendererRolloutDecision(
            rollout_profile=rollout_profile,
            policy_mode="off",
            enable_typed_public_renderer=False,
            matched_rule="typed_profile_model_not_allowlisted",
            reasons=(
                "shadow rollout is currently limited to claude-sonnet-4-20250514",
                f"observed model was {model_name}",
            ),
        )

    if task.session_privacy != ParentMemoryPrivacy.SHARED:
        return TypedPublicRendererRolloutDecision(
            rollout_profile=rollout_profile,
            policy_mode="off",
            enable_typed_public_renderer=False,
            matched_rule="typed_profile_private_task_excluded",
            reasons=(
                "typed public renderer rollout is limited to shared-output tasks",
                f"observed session privacy was {task.session_privacy.value}",
            ),
        )

    if workflow_id not in _HIGH_RISK_SHARED_WORKFLOWS:
        return TypedPublicRendererRolloutDecision(
            rollout_profile=rollout_profile,
            policy_mode="off",
            enable_typed_public_renderer=False,
            matched_rule="typed_profile_workflow_not_allowlisted",
            reasons=(
                "typed public renderer rollout is limited to the high-risk shared workflow subset",
                f"observed workflow was {workflow_id}",
            ),
        )

    return TypedPublicRendererRolloutDecision(
        rollout_profile=rollout_profile,
        policy_mode="shadow",
        enable_typed_public_renderer=True,
        matched_rule="typed_profile_claude_shared_high_risk_shadow",
        reasons=(
            "model is allowlisted for typed renderer shadow rollout",
            "workflow is in the high-risk shared rollout subset",
            "task is shared-output and eligible for shadow comparison",
        ),
    )


__all__ = [
    "ROLLOUT_PROFILE_TYPED_PUBLIC_RENDERER_CLAUDE_SHARED_HIGH_RISK_SHADOW_V1",
    "TypedPublicRendererRolloutDecision",
    "TypedPublicRendererRolloutMode",
    "decide_typed_public_renderer_rollout",
]
