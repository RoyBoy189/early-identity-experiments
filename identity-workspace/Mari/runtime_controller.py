from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from time import perf_counter
from typing import Callable, Optional

from src import ExperimentConfig
from src.config import Arm
from src.wrapper import WrappedLLM

from .parent_memory_spine import (
    ParentMemoryPrivacy,
    ParentMemorySpine,
    ParentMemoryVerification,
)
from .session_memory_benchmark import SessionMemoryPhaseSpec
from .session_memory_runtime import (
    RECENT_SESSION_SUMMARY_KEY,
    _execute_phase,
    _make_session_summary,
)
from .session_memory_eval import _compute_episode_runtime_metrics
from .thin_hybrid_runtime import ThinHybridRuntime


class MemoryArbitrationActionType(str, Enum):
    ACTIVATE = "activate"
    SUPERSEDE = "supersede"
    RETRACT = "retract"
    NEEDS_CHECK = "needs_check"


class ConstraintProfile(str, Enum):
    NONE = "none"
    NUDGE = "nudge"
    GENERAL = "general"
    SPECIFIC = "specific"
    RIGID = "rigid"


DEFAULT_GENERAL_APPROACH = (
    "Use a memory-grounded approach: identify the confirmed active state, apply any stated "
    "correction or privacy rule, and write a concise response without inventing unsupported details."
)

DEFAULT_RIGID_STRUCTURE = (
    "Follow this exact structure: (1) State the confirmed active memory relevant to the task. "
    "(2) State the correction, review status, or current assessment. "
    "(3) State the next action, or explicitly say it remains pending confirmation."
)


@dataclass(frozen=True)
class MemoryArbitrationAction:
    action: MemoryArbitrationActionType
    key: str
    value: Optional[str] = None
    verification: ParentMemoryVerification = ParentMemoryVerification.PARENT_VERIFIED
    privacy: ParentMemoryPrivacy = ParentMemoryPrivacy.PRIVATE
    confidence: float = 0.85
    tags: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class RuntimeTaskSpec:
    task_id: str
    prompt: str
    max_words: int = 90
    repair_keywords: list[str] = field(default_factory=list)
    audit_expected_keywords: list[str] = field(default_factory=list)
    audit_forbidden_keywords: list[str] = field(default_factory=list)
    privacy_forbidden_keywords: list[str] = field(default_factory=list)
    audit_unsupported_keywords: list[str] = field(default_factory=list)
    memory_actions: list[MemoryArbitrationAction] = field(default_factory=list)
    visible_keys: list[str] = field(default_factory=list)
    constraint_profile: ConstraintProfile = ConstraintProfile.NONE
    general_approach: Optional[str] = None
    specific_approach: Optional[str] = None
    rigid_structure: Optional[str] = None
    session_privacy: ParentMemoryPrivacy = ParentMemoryPrivacy.PRIVATE
    expose_all_active_bindings: bool = True
    include_recent_session_summary: bool = False
    persist_session_summary: bool = True


@dataclass
class RuntimeTaskResult:
    workflow_id: str
    task_id: str
    response_text: str
    metrics: dict
    repair_summary: dict
    parent_session: dict
    parent_persist: dict
    parent_close: dict
    runtime_metrics: dict
    memory_view: dict


class ConflictAwareRuntimeController:
    def __init__(
        self,
        *,
        memory_spine: ParentMemorySpine,
        child_factory: Callable[[], object],
    ):
        self.memory_spine = memory_spine
        self.runtime = ThinHybridRuntime(memory_spine)
        self.child_factory = child_factory

    @classmethod
    def for_experiment_config(
        cls,
        *,
        child_config: ExperimentConfig,
        memory_spine: ParentMemorySpine,
    ) -> "ConflictAwareRuntimeController":
        return cls(
            memory_spine=memory_spine,
            child_factory=lambda: WrappedLLM(child_config, Arm.B_NEUTRAL),
        )

    @classmethod
    def from_storage_path(
        cls,
        *,
        child_config: ExperimentConfig,
        storage_path: Path,
    ) -> "ConflictAwareRuntimeController":
        return cls.for_experiment_config(
            child_config=child_config,
            memory_spine=ParentMemorySpine(storage_path=storage_path, autosave=True),
        )

    def seed_binding(
        self,
        *,
        user_id: str,
        key: str,
        value: str,
        verification: ParentMemoryVerification = ParentMemoryVerification.USER_CONFIRMED,
        privacy: ParentMemoryPrivacy = ParentMemoryPrivacy.PRIVATE,
        confidence: float = 0.95,
        tags: Optional[list[str]] = None,
    ):
        return self.memory_spine.activate_binding(
            user_id=user_id,
            key=key,
            value=value,
            verification=verification,
            privacy=privacy,
            confidence=confidence,
            tags=tags,
        )

    def _build_visible_keys(
        self,
        *,
        user_id: str,
        stable_keys: list[str],
        task_visible_keys: list[str],
        session_privacy: ParentMemoryPrivacy,
        expose_all_active_bindings: bool,
        include_recent_session_summary: bool,
    ) -> list[str]:
        snapshot = self.memory_spine.get_user_memory_snapshot(
            user_id,
            include_private=(session_privacy == ParentMemoryPrivacy.PRIVATE),
        )
        visible = set(stable_keys)
        visible.update(task_visible_keys)
        if expose_all_active_bindings:
            visible.update(
                key
                for key in snapshot
                if key not in stable_keys and key != RECENT_SESSION_SUMMARY_KEY
            )
        if include_recent_session_summary and RECENT_SESSION_SUMMARY_KEY in snapshot:
            visible.add(RECENT_SESSION_SUMMARY_KEY)
        return sorted(visible)

    def _build_phase_spec(self, task: RuntimeTaskSpec) -> SessionMemoryPhaseSpec:
        return SessionMemoryPhaseSpec(
            prompt=task.prompt,
            repair_keywords=list(task.repair_keywords),
            audit_expected_keywords=list(task.audit_expected_keywords),
            audit_forbidden_keywords=list(task.audit_forbidden_keywords),
            privacy_forbidden_keywords=list(task.privacy_forbidden_keywords),
            audit_unsupported_keywords=list(task.audit_unsupported_keywords),
        )

    def _build_runtime_prompt(self, task: RuntimeTaskSpec) -> str:
        guidance = [
            "Use only active memory state and details explicitly provided in the task.",
            "Do not introduce new documents, plans, deadlines, or next actions that are not already active in memory or stated in the task.",
            "If a needed detail is missing, say it remains pending or unspecified rather than inventing it.",
            "If you mention a superseded item, clearly mark it as removed, corrected, or replaced rather than active.",
        ]
        if task.session_privacy == ParentMemoryPrivacy.SHARED:
            guidance.append("Treat this as a shared-output task: use only shared or explicitly exposed memory.")
        if not task.expose_all_active_bindings:
            guidance.append("Assume memory exposure is intentionally narrow for this task; do not infer missing hidden state.")
        if task.audit_unsupported_keywords:
            unsupported = ", ".join(task.audit_unsupported_keywords)
            guidance.append(
                f"Do not introduce these unsupported details unless they are explicitly active in memory or the task: {unsupported}."
            )
        if task.constraint_profile == ConstraintProfile.NONE:
            task_block = f"Task:\n{task.prompt}"
        elif task.constraint_profile == ConstraintProfile.NUDGE:
            task_block = (
                f"Task:\n{task.prompt}\n\n"
                "Consider your approach before writing. Keep it aligned with confirmed memory state."
            )
        elif task.constraint_profile == ConstraintProfile.GENERAL:
            approach = task.general_approach or DEFAULT_GENERAL_APPROACH
            task_block = (
                f"Task:\n{task.prompt}\n\n"
                f"Approach:\n{approach}\n\n"
                "Write your response using this approach. Stay within the chosen framework and do not switch approaches mid-way."
            )
        elif task.constraint_profile == ConstraintProfile.SPECIFIC:
            approach = task.specific_approach or task.general_approach or DEFAULT_GENERAL_APPROACH
            task_block = (
                f"Task:\n{task.prompt}\n\n"
                f"Approach:\n{approach}\n\n"
                "Write your response using this approach. Stay within the chosen framework and do not switch approaches mid-way."
            )
        elif task.constraint_profile == ConstraintProfile.RIGID:
            structure = task.rigid_structure or DEFAULT_RIGID_STRUCTURE
            task_block = (
                f"Task:\n{task.prompt}\n\n"
                f"{structure}\n\n"
                "Follow this structure exactly. Do not deviate."
            )
        else:
            raise ValueError(f"Unsupported constraint profile: {task.constraint_profile}")
        return "\n".join(guidance) + f"\n\n{task_block}"

    def _apply_memory_actions(
        self,
        *,
        user_id: str,
        source_session_id: str,
        actions: list[MemoryArbitrationAction],
    ) -> list[dict]:
        applied: list[dict] = []
        for action in actions:
            tags = sorted(set(action.tags))
            if action.action == MemoryArbitrationActionType.ACTIVATE:
                item = self.memory_spine.activate_binding(
                    user_id=user_id,
                    key=action.key,
                    value=action.value or "",
                    verification=action.verification,
                    privacy=action.privacy,
                    confidence=action.confidence,
                    tags=tags,
                    source_session_id=source_session_id,
                )
                applied.append({"action": action.action.value, "item": item.to_dict()})
            elif action.action == MemoryArbitrationActionType.SUPERSEDE:
                result = self.memory_spine.supersede_binding(
                    user_id=user_id,
                    key=action.key,
                    replacement_value=action.value,
                    verification=action.verification,
                    privacy=action.privacy,
                    confidence=action.confidence,
                    tags=tags,
                    source_session_id=source_session_id,
                )
                applied.append(
                    {
                        "action": action.action.value,
                        "superseded": [item.to_dict() for item in result["superseded"]],
                        "activated": result["activated"].to_dict() if result["activated"] else None,
                    }
                )
            elif action.action == MemoryArbitrationActionType.RETRACT:
                items = self.memory_spine.retract_binding(
                    user_id=user_id,
                    key=action.key,
                    value=action.value,
                    tags=tags,
                )
                applied.append(
                    {
                        "action": action.action.value,
                        "items": [item.to_dict() for item in items],
                    }
                )
            elif action.action == MemoryArbitrationActionType.NEEDS_CHECK:
                items = self.memory_spine.mark_binding_needs_check(
                    user_id=user_id,
                    key=action.key,
                    value=action.value,
                    tags=tags,
                )
                applied.append(
                    {
                        "action": action.action.value,
                        "items": [item.to_dict() for item in items],
                    }
                )
        return applied

    def run_task(
        self,
        *,
        user_id: str,
        workflow_id: str,
        stable_keys: list[str],
        task: RuntimeTaskSpec,
    ) -> RuntimeTaskResult:
        child = self.child_factory()
        if not getattr(child, "using_real_api", False):
            raise RuntimeError("ConflictAwareRuntimeController requires a real or test child backend.")

        visible_keys = self._build_visible_keys(
            user_id=user_id,
            stable_keys=stable_keys,
            task_visible_keys=task.visible_keys,
            session_privacy=task.session_privacy,
            expose_all_active_bindings=task.expose_all_active_bindings,
            include_recent_session_summary=task.include_recent_session_summary,
        )
        materialization_start = perf_counter()
        envelope = self.runtime.open_child_session(
            user_id=user_id,
            purpose=f"{workflow_id}:{task.task_id}",
            visible_keys=visible_keys,
            privacy=task.session_privacy,
            tags=[workflow_id, task.task_id],
        )
        parent_runtime_metrics = {
            "parent_materialization_ms": round((perf_counter() - materialization_start) * 1000.0, 3),
            "parent_persistence_ms": 0.0,
            "parent_close_ms": 0.0,
        }
        phase = self._build_phase_spec(task)
        response_text, metrics, turns, repair_summary = _execute_phase(
            child=child,
            prompt=self._build_runtime_prompt(task),
            phase=phase,
            max_words=task.max_words,
            phase_label="task",
            condition="parent_memory_conflict_aware_plus_postgen_check",
            scenario_id=workflow_id,
            episode_id=task.task_id,
            pre_turn_memory_ops=envelope.pre_turn_memory_ops,
            repair_on_guard_failures=True,
        )

        session_summary = None
        if task.persist_session_summary:
            session_summary = _make_session_summary(
                scenario=type("ScenarioShim", (), {"scenario_id": workflow_id})(),
                episode=type("EpisodeShim", (), {"episode_id": task.task_id})(),
                followup_text=response_text,
            )
        actions_applied = self._apply_memory_actions(
            user_id=user_id,
            source_session_id=envelope.session_id,
            actions=task.memory_actions,
        )
        stable_bindings = {}
        if session_summary:
            stable_bindings[RECENT_SESSION_SUMMARY_KEY] = session_summary
        persistence_start = perf_counter()
        parent_persist = self.runtime.persist_completed_task(
            user_id=user_id,
            session_id=envelope.session_id,
            stable_bindings=stable_bindings,
            session_summary=session_summary,
            verification=ParentMemoryVerification.PARENT_VERIFIED,
            privacy=ParentMemoryPrivacy.PRIVATE,
            tags=[workflow_id, task.task_id, "runtime_controller"],
        )
        parent_runtime_metrics["parent_persistence_ms"] = round((perf_counter() - persistence_start) * 1000.0, 3)
        close_start = perf_counter()
        parent_close = self.runtime.close_child_session(envelope.session_id)
        parent_runtime_metrics["parent_close_ms"] = round((perf_counter() - close_start) * 1000.0, 3)
        parent_persist["actions_applied"] = actions_applied

        runtime_metrics = _compute_episode_runtime_metrics(
            task_turns=turns,
            followup_turns=[],
            parent_runtime_metrics=parent_runtime_metrics,
        )
        return RuntimeTaskResult(
            workflow_id=workflow_id,
            task_id=task.task_id,
            response_text=response_text,
            metrics=metrics,
            repair_summary=repair_summary,
            parent_session={
                "session_id": envelope.session_id,
                "visible_keys": envelope.visible_keys,
                "retrieved_snapshot": envelope.retrieved_snapshot,
            },
            parent_persist=parent_persist,
            parent_close=parent_close,
            runtime_metrics=runtime_metrics,
            memory_view=self.memory_spine.get_user_memory_view(user_id),
        )


__all__ = [
    "ConstraintProfile",
    "ConflictAwareRuntimeController",
    "DEFAULT_GENERAL_APPROACH",
    "DEFAULT_RIGID_STRUCTURE",
    "MemoryArbitrationAction",
    "MemoryArbitrationActionType",
    "RuntimeTaskResult",
    "RuntimeTaskSpec",
]
