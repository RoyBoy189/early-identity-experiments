from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Literal

from .parent_memory_spine import ParentMemorySpine
from .parent_release_gate_runtime_controller import ParentReleaseGateRuntimeController
from .release_gate_policy import ReleaseGatePolicyDecision, decide_release_gate_policy
from .runtime_controller import ConflictAwareRuntimeController, RuntimeTaskSpec


ReleaseGatePolicyMode = Literal["off", "shadow", "enforce"]


@dataclass(frozen=True)
class ReleaseGateRuntimeSelection:
    policy_mode: ReleaseGatePolicyMode
    controller_kind: str
    shadow_mode: bool
    policy_decision: ReleaseGatePolicyDecision


def build_runtime_controller_for_task(
    *,
    memory_spine: ParentMemorySpine,
    child_factory: Callable[[], object],
    model_name: str,
    workflow_id: str,
    task: RuntimeTaskSpec,
    policy_mode: ReleaseGatePolicyMode = "off",
) -> tuple[object, ReleaseGateRuntimeSelection]:
    decision = decide_release_gate_policy(
        model_name=model_name,
        workflow_id=workflow_id,
        task=task,
    )

    if policy_mode not in {"off", "shadow", "enforce"}:
        raise ValueError(f"Unsupported release gate policy mode: {policy_mode}")

    if policy_mode == "off" or not decision.enable_release_gate:
        return ConflictAwareRuntimeController(
            memory_spine=memory_spine,
            child_factory=child_factory,
        ), ReleaseGateRuntimeSelection(
            policy_mode=policy_mode,
            controller_kind="conflict_aware_runtime",
            shadow_mode=False,
            policy_decision=decision,
        )

    shadow_mode = policy_mode == "shadow"
    controller_kind = "parent_release_gate_shadow" if shadow_mode else "parent_release_gate_enforced"
    return ParentReleaseGateRuntimeController(
        memory_spine=memory_spine,
        child_factory=child_factory,
        enable_release_gate=True,
        shadow_mode=shadow_mode,
    ), ReleaseGateRuntimeSelection(
        policy_mode=policy_mode,
        controller_kind=controller_kind,
        shadow_mode=shadow_mode,
        policy_decision=decision,
    )


__all__ = [
    "ReleaseGatePolicyMode",
    "ReleaseGateRuntimeSelection",
    "build_runtime_controller_for_task",
]
