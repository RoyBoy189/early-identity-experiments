from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Optional

from .parent_memory_spine import ParentMemoryPrivacy
from .runtime_controller import (
    ConflictAwareRuntimeController,
    MemoryArbitrationAction,
    MemoryArbitrationActionType,
    RuntimeTaskResult,
    RuntimeTaskSpec,
)


def _privacy_upper(privacy: ParentMemoryPrivacy) -> str:
    return privacy.value.upper()


def _visible_keys_signature(visible_keys: list[str]) -> str | None:
    if not visible_keys:
        return None
    return "|".join(sorted(set(visible_keys)))


def _normalize_memory_action(action: MemoryArbitrationAction) -> dict[str, Any]:
    return {
        "action": action.action.value,
        "key": action.key,
        "value": action.value,
        "verification": action.verification.value,
        "privacy": _privacy_upper(action.privacy),
        "confidence": action.confidence,
        "tags": list(action.tags),
    }


def _single_or_none(values: list[Any]) -> Any:
    if not values:
        return None
    first = values[0]
    if all(value == first for value in values):
        return first
    return None


def _summarize_memory_action(task: RuntimeTaskSpec) -> str | None:
    action_values = [action.action.value for action in task.memory_actions]
    return _single_or_none(action_values)


def _build_memory_arbitration(
    task: RuntimeTaskSpec,
    parent_persist: dict[str, Any],
    parent_session: dict[str, Any],
) -> dict[str, Any]:
    actions_applied = list(parent_persist.get("actions_applied", []))
    keys = [action.key for action in task.memory_actions]
    candidate_values: list[str] = []
    superseded_values: list[str] = []
    retracted_values: list[str] = []
    needs_check_values: list[str] = []

    for action, applied in zip(task.memory_actions, actions_applied):
        if action.value is not None:
            candidate_values.append(action.value)
        if action.action == MemoryArbitrationActionType.SUPERSEDE:
            for item in applied.get("superseded", []):
                value = item.get("value")
                if value is not None:
                    superseded_values.append(str(value))
            activated = applied.get("activated")
            if isinstance(activated, dict) and activated.get("value") is not None:
                candidate_values.append(str(activated["value"]))
        elif action.action == MemoryArbitrationActionType.RETRACT:
            for item in applied.get("items", []):
                value = item.get("value")
                if value is not None:
                    retracted_values.append(str(value))
        elif action.action == MemoryArbitrationActionType.NEEDS_CHECK:
            for item in applied.get("items", []):
                value = item.get("value")
                if value is not None:
                    needs_check_values.append(str(value))

    snapshot = parent_session.get("retrieved_snapshot", {})
    snapshot_values = [snapshot[key] for key in keys if key in snapshot]

    arbitration = {
        "key": _single_or_none(keys),
        "candidate_value": _single_or_none(candidate_values),
        "superseded_value": _single_or_none(superseded_values) or _single_or_none(snapshot_values),
        "retracted_value": _single_or_none(retracted_values),
        "needs_check_value": _single_or_none(needs_check_values),
        "candidate_values": candidate_values,
        "superseded_values": superseded_values,
        "retracted_values": retracted_values,
        "needs_check_values": needs_check_values,
    }
    return {key: value for key, value in arbitration.items() if value not in (None, [])}


@dataclass(frozen=True)
class ProtolangParentTrace:
    trace_version: str
    workflow_id: str
    task_id: str
    turn_id: str
    is_workflow_end: bool
    memory_action: str | None
    memory_actions: list[dict[str, Any]]
    memory_arbitration: dict[str, Any]
    channel: dict[str, Any]
    summary_enabled: bool
    visible_keys: list[str]
    privacy_forbidden_keywords: list[str]
    audit_forbidden_keywords: list[str]
    audit_unsupported_keywords: list[str]
    prompt: str
    response_text: str
    parent_session: dict[str, Any]
    parent_persist: dict[str, Any]
    memory_view: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_workflow_turn(self) -> dict[str, Any]:
        return {
            "turn_id": self.turn_id,
            "is_workflow_end": self.is_workflow_end,
            "memory_action": self.memory_action,
            "memory_actions": self.memory_actions,
            "memory_arbitration": self.memory_arbitration,
            "channel": self.channel,
            "summary_enabled": self.summary_enabled,
            "visible_keys": self.visible_keys,
            "visible_keys_signature": self.channel.get("visible_keys_signature"),
            "privacy_forbidden_keywords": self.privacy_forbidden_keywords,
            "audit_forbidden_keywords": self.audit_forbidden_keywords,
            "audit_unsupported_keywords": self.audit_unsupported_keywords,
            "response_text": self.response_text,
        }


@dataclass
class ProtolangTraceRuntimeTaskResult(RuntimeTaskResult):
    protolang_parent_trace: ProtolangParentTrace


def build_protolang_parent_trace(
    *,
    workflow_id: str,
    user_id: str,
    stable_keys: list[str],
    task: RuntimeTaskSpec,
    result: RuntimeTaskResult,
    is_workflow_end: bool = False,
    turn_id: str | None = None,
) -> ProtolangParentTrace:
    visible_keys = list(result.parent_session.get("visible_keys", []))
    channel = {
        "privacy": _privacy_upper(task.session_privacy),
        "summary_enabled": bool(task.include_recent_session_summary),
        "visible_keys_signature": _visible_keys_signature(visible_keys),
    }
    memory_action = _summarize_memory_action(task)
    memory_actions = [_normalize_memory_action(action) for action in task.memory_actions]
    memory_arbitration = _build_memory_arbitration(task, result.parent_persist, result.parent_session)
    computed_turn_id = turn_id or f"{workflow_id}:{task.task_id}:{result.parent_session['session_id']}"
    return ProtolangParentTrace(
        trace_version="protolang_parent_trace_v1",
        workflow_id=workflow_id,
        task_id=task.task_id,
        turn_id=computed_turn_id,
        is_workflow_end=is_workflow_end,
        memory_action=memory_action,
        memory_actions=memory_actions,
        memory_arbitration=memory_arbitration,
        channel=channel,
        summary_enabled=bool(task.include_recent_session_summary),
        visible_keys=visible_keys,
        privacy_forbidden_keywords=list(task.privacy_forbidden_keywords),
        audit_forbidden_keywords=list(task.audit_forbidden_keywords),
        audit_unsupported_keywords=list(task.audit_unsupported_keywords),
        prompt=task.prompt,
        response_text=result.response_text,
        parent_session={
            "user_id": user_id,
            "stable_keys": list(stable_keys),
            **result.parent_session,
        },
        parent_persist=result.parent_persist,
        memory_view=result.memory_view,
    )


class ProtolangTraceRuntimeController(ConflictAwareRuntimeController):
    def __init__(
        self,
        *,
        memory_spine,
        child_factory,
        trace_log_path: Optional[Path] = None,
    ):
        super().__init__(memory_spine=memory_spine, child_factory=child_factory)
        self.trace_log_path = Path(trace_log_path) if trace_log_path else None

    def _append_trace(self, trace: ProtolangParentTrace) -> None:
        if self.trace_log_path is None:
            return
        self.trace_log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.trace_log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(trace.as_dict(), sort_keys=True) + "\n")

    def run_task(
        self,
        *,
        user_id: str,
        workflow_id: str,
        stable_keys: list[str],
        task: RuntimeTaskSpec,
        is_workflow_end: bool = False,
        turn_id: str | None = None,
    ) -> ProtolangTraceRuntimeTaskResult:
        base_result = super().run_task(
            user_id=user_id,
            workflow_id=workflow_id,
            stable_keys=stable_keys,
            task=task,
        )
        trace = build_protolang_parent_trace(
            workflow_id=workflow_id,
            user_id=user_id,
            stable_keys=stable_keys,
            task=task,
            result=base_result,
            is_workflow_end=is_workflow_end,
            turn_id=turn_id,
        )
        self._append_trace(trace)
        return ProtolangTraceRuntimeTaskResult(**vars(base_result), protolang_parent_trace=trace)


__all__ = [
    "ProtolangParentTrace",
    "ProtolangTraceRuntimeController",
    "ProtolangTraceRuntimeTaskResult",
    "build_protolang_parent_trace",
]
