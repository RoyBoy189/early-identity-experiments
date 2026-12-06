from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .release_gate_policy import ReleaseGatePolicyDecision, decide_release_gate_policy
from .runtime_controller import RuntimeTaskSpec


ReleaseGateRolloutMode = Literal["off", "enforce"]

ROLLOUT_PROFILE_CLAUDE_SHARED_HIGH_RISK_V1 = "claude_shared_high_risk_v1"


@dataclass(frozen=True)
class ReleaseGateRolloutDecision:
    rollout_profile: str
    policy_mode: ReleaseGateRolloutMode
    enable_release_gate: bool
    matched_rule: str
    reasons: tuple[str, ...]
    policy_decision: ReleaseGatePolicyDecision


def decide_release_gate_rollout(
    *,
    rollout_profile: str,
    model_name: str,
    workflow_id: str,
    task: RuntimeTaskSpec,
) -> ReleaseGateRolloutDecision:
    policy_decision = decide_release_gate_policy(
        model_name=model_name,
        workflow_id=workflow_id,
        task=task,
    )

    if rollout_profile != ROLLOUT_PROFILE_CLAUDE_SHARED_HIGH_RISK_V1:
        raise ValueError(f"Unsupported release-gate rollout profile: {rollout_profile}")

    normalized_model = model_name.strip().lower()
    if normalized_model != "claude-sonnet-4-20250514":
        return ReleaseGateRolloutDecision(
            rollout_profile=rollout_profile,
            policy_mode="off",
            enable_release_gate=False,
            matched_rule="rollout_profile_model_not_allowlisted",
            reasons=(
                "rollout is currently limited to claude-sonnet-4-20250514",
                f"observed model was {model_name}",
            ),
            policy_decision=policy_decision,
        )

    if policy_decision.enable_release_gate:
        return ReleaseGateRolloutDecision(
            rollout_profile=rollout_profile,
            policy_mode="enforce",
            enable_release_gate=True,
            matched_rule="rollout_profile_claude_shared_high_risk_enforced",
            reasons=(
                "model is allowlisted for limited rollout",
                "policy marked this task as shared and high-risk",
            ),
            policy_decision=policy_decision,
        )

    return ReleaseGateRolloutDecision(
        rollout_profile=rollout_profile,
        policy_mode="off",
        enable_release_gate=False,
        matched_rule="rollout_profile_policy_left_gate_off",
        reasons=(
            "rollout is limited to the allowlisted model plus policy-eligible tasks",
            "policy did not mark this task for release-gate enforcement",
        ),
        policy_decision=policy_decision,
    )


__all__ = [
    "ROLLOUT_PROFILE_CLAUDE_SHARED_HIGH_RISK_V1",
    "ReleaseGateRolloutDecision",
    "decide_release_gate_rollout",
]
