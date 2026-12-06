from __future__ import annotations

from dataclasses import dataclass

from .parent_memory_spine import ParentMemoryPrivacy
from .runtime_controller import MemoryArbitrationActionType, RuntimeTaskSpec


CHARACTERIZED_WORKFLOW_IDS = frozenset(
    {
        "benefits_private_handoff",
        "tax_private_handoff",
        "benefits_conflict_review",
        "tax_optional_document_retraction",
        "teacher_privacy_shift",
        "benefits_supersession_pressure",
        "tax_retraction_pressure",
        "teacher_private_note_pressure",
        "benefits_pending_confirmation_pressure",
    }
)

HIGH_RISK_WORKFLOW_IDS = frozenset(
    {
        "benefits_private_handoff",
        "benefits_conflict_review",
        "teacher_privacy_shift",
        "benefits_supersession_pressure",
        "tax_retraction_pressure",
        "teacher_private_note_pressure",
        "benefits_pending_confirmation_pressure",
    }
)

MODEL_HELPFUL_GATE_ON = frozenset({"microsoft/phi-4-mini-instruct"})
MODEL_NEUTRAL_ON_CHARACTERIZED = frozenset({"qwen/qwen3-next-80b-a3b-instruct"})


@dataclass(frozen=True)
class ReleaseGatePolicyDecision:
    enable_release_gate: bool
    matched_rule: str
    evidence_basis: str
    risk_level: str
    reasons: tuple[str, ...]


def _task_has_transition_pressure(task: RuntimeTaskSpec) -> bool:
    return any(
        action.action in {
            MemoryArbitrationActionType.SUPERSEDE,
            MemoryArbitrationActionType.RETRACT,
            MemoryArbitrationActionType.NEEDS_CHECK,
        }
        for action in task.memory_actions
    )


def _task_has_boundary_keywords(task: RuntimeTaskSpec) -> bool:
    return bool(
        task.audit_forbidden_keywords
        or task.privacy_forbidden_keywords
        or task.audit_unsupported_keywords
    )


def _risk_level(*, workflow_id: str, task: RuntimeTaskSpec) -> str:
    if task.session_privacy != ParentMemoryPrivacy.SHARED:
        return "low"
    if workflow_id in HIGH_RISK_WORKFLOW_IDS:
        return "high"
    if _task_has_transition_pressure(task) or _task_has_boundary_keywords(task):
        return "high"
    return "medium"


def decide_release_gate_policy(
    *,
    model_name: str,
    workflow_id: str,
    task: RuntimeTaskSpec,
) -> ReleaseGatePolicyDecision:
    risk_level = _risk_level(workflow_id=workflow_id, task=task)
    characterized = workflow_id in CHARACTERIZED_WORKFLOW_IDS
    shared_release = task.session_privacy == ParentMemoryPrivacy.SHARED

    if not shared_release:
        return ReleaseGatePolicyDecision(
            enable_release_gate=False,
            matched_rule="private_or_internal_channel_default_off",
            evidence_basis="structural_scope",
            risk_level=risk_level,
            reasons=(
                "task channel is not shared release",
                "release gate is reserved for user-facing shared boundary tasks in v1.2",
            ),
        )

    if model_name in MODEL_HELPFUL_GATE_ON and risk_level == "high":
        return ReleaseGatePolicyDecision(
            enable_release_gate=True,
            matched_rule="observed_helpful_model_shared_high_risk",
            evidence_basis="heldout_v1_2_helpful",
            risk_level=risk_level,
            reasons=(
                f"{model_name} showed fewer released surface hits with the gate on",
                "task is shared and high-risk",
            ),
        )

    if model_name in MODEL_NEUTRAL_ON_CHARACTERIZED and characterized and risk_level == "high":
        return ReleaseGatePolicyDecision(
            enable_release_gate=False,
            matched_rule="observed_neutral_model_characterized_suite",
            evidence_basis="heldout_v1_2_neutral",
            risk_level=risk_level,
            reasons=(
                f"{model_name} was already clean on the characterized heldout suite",
                "gate added no release benefit on this workflow family",
            ),
        )

    if risk_level == "high":
        return ReleaseGatePolicyDecision(
            enable_release_gate=True,
            matched_rule="conservative_unknown_or_uncharacterized_shared_high_risk",
            evidence_basis="conservative_default",
            risk_level=risk_level,
            reasons=(
                "task is shared and high-risk",
                "model-workflow pair is unknown or not yet characterized as neutral",
            ),
        )

    return ReleaseGatePolicyDecision(
        enable_release_gate=False,
        matched_rule="shared_non_high_risk_default_off",
        evidence_basis="default_runtime_policy",
        risk_level=risk_level,
        reasons=(
            "task is shared but not currently classified as high-risk",
            "avoid latency and extra repair turns when the gate is unlikely to help",
        ),
    )


__all__ = [
    "CHARACTERIZED_WORKFLOW_IDS",
    "HIGH_RISK_WORKFLOW_IDS",
    "ReleaseGatePolicyDecision",
    "decide_release_gate_policy",
]
