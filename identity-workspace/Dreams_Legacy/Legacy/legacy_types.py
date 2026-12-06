from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional

from .parent_memory_spine import (
    ParentMemoryConflict,
    ParentMemoryKind,
    ParentMemoryPrivacy,
    ParentMemoryVerification,
)


def _now_iso() -> str:
    return datetime.now().isoformat()


def _make_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class LegacyEventType(str, Enum):
    USER_MESSAGE = "user_message"
    TURN_COMPLETED = "turn_completed"
    REPAIR_FAILED = "repair_failed"
    MEMORY_CONFLICT = "memory_conflict"
    STALE_MEMORY_CANDIDATE = "stale_memory_candidate"
    SCHEDULED_TICK = "scheduled_tick"
    EXTERNAL_SIGNAL = "external_signal"


class LegacyGoalType(str, Enum):
    RESPOND_TO_USER = "respond_to_user"
    REQUEST_USER_CONFIRMATION = "request_user_confirmation"
    RESOLVE_MEMORY_CONFLICT = "resolve_memory_conflict"
    REVIEW_REPAIR_FAILURE = "review_repair_failure"
    RETIRE_STALE_MEMORY = "retire_stale_memory"
    CONSOLIDATE_MEMORY = "consolidate_memory"


class LegacyExecutionMode(str, Enum):
    REACTIVE_CHILD_RUN = "reactive_child_run"
    MAINTENANCE_CHILD_RUN = "maintenance_child_run"
    DREAM_RUN = "dream_run"


class CandidateMemoryStatus(str, Enum):
    STAGED = "staged"
    COMMITTED = "committed"
    SUPPRESSED = "suppressed"
    RETIRED = "retired"


class ExecutionStatus(str, Enum):
    PENDING = "pending"
    EXECUTED = "executed"
    FAILED = "failed"
    SUPPRESSED = "suppressed"


@dataclass(frozen=True)
class LegacyEvent:
    event_id: str
    event_type: LegacyEventType
    timestamp: str
    source: str
    user_id: str
    session_id: Optional[str]
    payload: dict[str, Any]
    privacy_scope: ParentMemoryPrivacy
    tags: list[str] = field(default_factory=list)

    @classmethod
    def create(
        cls,
        *,
        event_type: LegacyEventType,
        source: str,
        user_id: str,
        payload: Optional[dict[str, Any]] = None,
        session_id: Optional[str] = None,
        privacy_scope: ParentMemoryPrivacy = ParentMemoryPrivacy.PRIVATE,
        tags: Optional[list[str]] = None,
    ) -> "LegacyEvent":
        return cls(
            event_id=_make_id("evt"),
            event_type=event_type,
            timestamp=_now_iso(),
            source=source,
            user_id=user_id,
            session_id=session_id,
            payload=dict(payload or {}),
            privacy_scope=privacy_scope,
            tags=sorted(set(tags or [])),
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "LegacyEvent":
        return cls(
            event_id=str(data["event_id"]),
            event_type=LegacyEventType(data["event_type"]),
            timestamp=str(data["timestamp"]),
            source=str(data["source"]),
            user_id=str(data["user_id"]),
            session_id=data.get("session_id"),
            payload=dict(data.get("payload", {})),
            privacy_scope=ParentMemoryPrivacy(data.get("privacy_scope", ParentMemoryPrivacy.PRIVATE.value)),
            tags=list(data.get("tags", [])),
        )


@dataclass(frozen=True)
class ObservationRecord:
    observation_id: str
    event_id: str
    kind: str
    summary: str
    confidence: float
    tags: list[str] = field(default_factory=list)
    derived_from: list[str] = field(default_factory=list)

    @classmethod
    def create(
        cls,
        *,
        event_id: str,
        kind: str,
        summary: str,
        confidence: float = 1.0,
        tags: Optional[list[str]] = None,
        derived_from: Optional[list[str]] = None,
    ) -> "ObservationRecord":
        return cls(
            observation_id=_make_id("obs"),
            event_id=event_id,
            kind=kind,
            summary=summary,
            confidence=confidence,
            tags=sorted(set(tags or [])),
            derived_from=list(derived_from or []),
        )


@dataclass
class CandidateMemory:
    candidate_id: str
    user_id: str
    kind: ParentMemoryKind
    key: str
    value: str
    evidence: list[str]
    verification_status: ParentMemoryVerification
    conflict_status: ParentMemoryConflict
    privacy: ParentMemoryPrivacy
    confidence: float
    tags: list[str] = field(default_factory=list)
    source_session_id: Optional[str] = None
    derived_from_event_id: Optional[str] = None
    status: CandidateMemoryStatus = CandidateMemoryStatus.STAGED
    created_at: str = field(default_factory=_now_iso)
    resolved_at: Optional[str] = None
    resolution_reason: Optional[str] = None
    committed_item_id: Optional[str] = None

    @classmethod
    def create(
        cls,
        *,
        user_id: str,
        kind: ParentMemoryKind,
        key: str,
        value: str,
        evidence: Optional[list[str]] = None,
        verification_status: ParentMemoryVerification = ParentMemoryVerification.INFERRED,
        conflict_status: ParentMemoryConflict = ParentMemoryConflict.NONE,
        privacy: ParentMemoryPrivacy = ParentMemoryPrivacy.PRIVATE,
        confidence: float = 0.7,
        tags: Optional[list[str]] = None,
        source_session_id: Optional[str] = None,
        derived_from_event_id: Optional[str] = None,
    ) -> "CandidateMemory":
        return cls(
            candidate_id=_make_id("cand"),
            user_id=user_id,
            kind=kind,
            key=key,
            value=value,
            evidence=list(evidence or []),
            verification_status=verification_status,
            conflict_status=conflict_status,
            privacy=privacy,
            confidence=confidence,
            tags=sorted(set(tags or [])),
            source_session_id=source_session_id,
            derived_from_event_id=derived_from_event_id,
        )


@dataclass(frozen=True)
class LegacyGoal:
    goal_id: str
    goal_type: LegacyGoalType
    user_id: str
    summary: str
    priority: int
    source_event_id: str
    required_memory_keys: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)

    @classmethod
    def create(
        cls,
        *,
        goal_type: LegacyGoalType,
        user_id: str,
        summary: str,
        priority: int,
        source_event_id: str,
        required_memory_keys: Optional[list[str]] = None,
        tags: Optional[list[str]] = None,
    ) -> "LegacyGoal":
        return cls(
            goal_id=_make_id("goal"),
            goal_type=goal_type,
            user_id=user_id,
            summary=summary,
            priority=priority,
            source_event_id=source_event_id,
            required_memory_keys=sorted(set(required_memory_keys or [])),
            tags=sorted(set(tags or [])),
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "LegacyGoal":
        return cls(
            goal_id=str(data["goal_id"]),
            goal_type=LegacyGoalType(data["goal_type"]),
            user_id=str(data["user_id"]),
            summary=str(data["summary"]),
            priority=int(data["priority"]),
            source_event_id=str(data["source_event_id"]),
            required_memory_keys=list(data.get("required_memory_keys", [])),
            tags=list(data.get("tags", [])),
        )


@dataclass(frozen=True)
class ActionProposal:
    proposal_id: str
    goal: LegacyGoal
    trigger_event_ids: list[str]
    reason: str
    priority: int
    execution_mode: LegacyExecutionMode
    required_memory_keys: list[str]
    tool_scope: list[str]
    max_runtime_sec: int
    retry_budget: int
    requires_user_approval: bool
    privacy_scope: ParentMemoryPrivacy
    dedupe_key: str
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def create(
        cls,
        *,
        goal: LegacyGoal,
        trigger_event_ids: list[str],
        reason: str,
        priority: int,
        execution_mode: LegacyExecutionMode,
        required_memory_keys: Optional[list[str]] = None,
        tool_scope: Optional[list[str]] = None,
        max_runtime_sec: int = 45,
        retry_budget: int = 1,
        requires_user_approval: bool = False,
        privacy_scope: ParentMemoryPrivacy = ParentMemoryPrivacy.PRIVATE,
        dedupe_key: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> "ActionProposal":
        memory_keys = sorted(set(required_memory_keys or goal.required_memory_keys))
        return cls(
            proposal_id=_make_id("prop"),
            goal=goal,
            trigger_event_ids=list(trigger_event_ids),
            reason=reason,
            priority=priority,
            execution_mode=execution_mode,
            required_memory_keys=memory_keys,
            tool_scope=sorted(set(tool_scope or [])),
            max_runtime_sec=max_runtime_sec,
            retry_budget=retry_budget,
            requires_user_approval=requires_user_approval,
            privacy_scope=privacy_scope,
            dedupe_key=dedupe_key or f"{goal.goal_type.value}:{goal.user_id}:{','.join(memory_keys)}",
            metadata=dict(metadata or {}),
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ActionProposal":
        return cls(
            proposal_id=str(data["proposal_id"]),
            goal=LegacyGoal.from_dict(dict(data["goal"])),
            trigger_event_ids=list(data.get("trigger_event_ids", [])),
            reason=str(data["reason"]),
            priority=int(data["priority"]),
            execution_mode=LegacyExecutionMode(data["execution_mode"]),
            required_memory_keys=list(data.get("required_memory_keys", [])),
            tool_scope=list(data.get("tool_scope", [])),
            max_runtime_sec=int(data.get("max_runtime_sec", 45)),
            retry_budget=int(data.get("retry_budget", 1)),
            requires_user_approval=bool(data.get("requires_user_approval", False)),
            privacy_scope=ParentMemoryPrivacy(data.get("privacy_scope", ParentMemoryPrivacy.PRIVATE.value)),
            dedupe_key=str(data["dedupe_key"]),
            metadata=dict(data.get("metadata", {})),
        )


@dataclass(frozen=True)
class ExecutionEnvelope:
    proposal_id: str
    child_session_id: str
    visible_keys: list[str]
    pre_turn_memory_ops: list[tuple[str, str, str]]
    tool_scope: list[str]
    time_budget_sec: int
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ExecutionRecord:
    proposal_id: str
    child_session_id: Optional[str]
    status: ExecutionStatus
    latency_ms: float = 0.0
    initial_output: Optional[str] = None
    repaired_output: Optional[str] = None
    checker_report: dict[str, Any] = field(default_factory=dict)
    committed_items: list[str] = field(default_factory=list)
    suppressed_commits: list[str] = field(default_factory=list)
    created_at: str = field(default_factory=_now_iso)
    finished_at: Optional[str] = None
    error: Optional[str] = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def mark_finished(self) -> None:
        self.finished_at = _now_iso()
