from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .legacy_types import (
    CandidateMemory,
    LegacyEvent,
    LegacyEventType,
    ObservationRecord,
)
from .parent_memory_spine import ParentMemoryKind, ParentMemoryPrivacy, ParentMemoryVerification


def _clip(text: str, *, max_chars: int = 120) -> str:
    compact = " ".join(text.split())
    if len(compact) <= max_chars:
        return compact
    return compact[: max_chars - 4].rstrip() + " ..."


def _binding_digest(bindings: dict[str, str], *, max_pairs: int = 3) -> str:
    if not bindings:
        return ""
    pairs = [f"{key}={value}" for key, value in sorted(bindings.items())[:max_pairs]]
    return _clip("; ".join(pairs), max_chars=180)


def _compose_session_summary(session_summary: str, candidate_bindings: dict[str, str]) -> str:
    binding_keys = sorted(candidate_bindings)[:3]
    if binding_keys:
        return _clip(
            f"Updated keys: {', '.join(binding_keys)}. Session note: {session_summary}",
            max_chars=280,
        )
    return _clip(session_summary, max_chars=280)


@dataclass(frozen=True)
class EventIngestResult:
    event: LegacyEvent
    observations: list[ObservationRecord] = field(default_factory=list)
    candidate_memories: list[CandidateMemory] = field(default_factory=list)


class LegacyEventIngestor:
    def ingest_user_message(
        self,
        *,
        user_id: str,
        text: str,
        source: str = "user",
        session_id: Optional[str] = None,
        privacy_scope: ParentMemoryPrivacy = ParentMemoryPrivacy.PRIVATE,
        tags: Optional[list[str]] = None,
        requires_followup: bool = False,
        followup_prompt: Optional[str] = None,
        required_keywords: Optional[list[str]] = None,
        forbidden_keywords: Optional[list[str]] = None,
    ) -> EventIngestResult:
        event = LegacyEvent.create(
            event_type=LegacyEventType.USER_MESSAGE,
            source=source,
            user_id=user_id,
            session_id=session_id,
            payload={
                "text": text,
                "requires_followup": requires_followup,
                "followup_prompt": followup_prompt or text,
                "required_keywords": list(required_keywords or []),
                "forbidden_keywords": list(forbidden_keywords or []),
            },
            privacy_scope=privacy_scope,
            tags=tags,
        )
        observation = ObservationRecord.create(
            event_id=event.event_id,
            kind="user_message",
            summary=_clip(text),
            confidence=1.0,
            tags=tags,
        )
        return EventIngestResult(event=event, observations=[observation])

    def ingest_turn_completion(
        self,
        *,
        user_id: str,
        session_id: str,
        source: str = "mari_runtime",
        candidate_bindings: Optional[dict[str, str]] = None,
        session_summary: Optional[str] = None,
        privacy_scope: ParentMemoryPrivacy = ParentMemoryPrivacy.PRIVATE,
        tags: Optional[list[str]] = None,
        confidence: float = 0.8,
        verification_status: ParentMemoryVerification = ParentMemoryVerification.INFERRED,
    ) -> EventIngestResult:
        event = LegacyEvent.create(
            event_type=LegacyEventType.TURN_COMPLETED,
            source=source,
            user_id=user_id,
            session_id=session_id,
            payload={
                "candidate_binding_count": len(candidate_bindings or {}),
                "has_session_summary": bool(session_summary),
            },
            privacy_scope=privacy_scope,
            tags=tags,
        )
        observations = [
            ObservationRecord.create(
                event_id=event.event_id,
                kind="turn_completed",
                summary=f"Turn completed with {len(candidate_bindings or {})} candidate bindings.",
                confidence=1.0,
                tags=tags,
                derived_from=[session_id],
            )
        ]
        candidates: list[CandidateMemory] = []
        session_bindings = dict(candidate_bindings or {})
        for key, value in (candidate_bindings or {}).items():
            candidates.append(
                CandidateMemory.create(
                    user_id=user_id,
                    kind=ParentMemoryKind.BINDING,
                    key=key,
                    value=value,
                    evidence=[f"turn_completion:{session_id}"],
                    verification_status=verification_status,
                    privacy=privacy_scope,
                    confidence=confidence,
                    tags=tags,
                    source_session_id=session_id,
                    derived_from_event_id=event.event_id,
                )
            )
        if session_summary:
            digest = _binding_digest(session_bindings)
            evidence = [_clip(session_summary)]
            if digest:
                evidence.append(digest)
            candidates.append(
                CandidateMemory.create(
                    user_id=user_id,
                    kind=ParentMemoryKind.SESSION_SUMMARY,
                    key=f"session_summary:{session_id}",
                    value=_compose_session_summary(session_summary, session_bindings),
                    evidence=evidence,
                    verification_status=ParentMemoryVerification.PARENT_VERIFIED,
                    privacy=privacy_scope,
                    confidence=max(confidence, 0.8),
                    tags=tags,
                    source_session_id=session_id,
                    derived_from_event_id=event.event_id,
                )
            )
        return EventIngestResult(event=event, observations=observations, candidate_memories=candidates)

    def ingest_memory_conflict(
        self,
        *,
        user_id: str,
        key: str,
        conflicting_values: list[str],
        conflict_capsule: Optional[dict] = None,
        requires_confirmation: bool = False,
        source: str = "memory_spine",
        session_id: Optional[str] = None,
        privacy_scope: ParentMemoryPrivacy = ParentMemoryPrivacy.PRIVATE,
        tags: Optional[list[str]] = None,
    ) -> EventIngestResult:
        event = LegacyEvent.create(
            event_type=LegacyEventType.MEMORY_CONFLICT,
            source=source,
            user_id=user_id,
            session_id=session_id,
            payload={
                "key": key,
                "conflicting_values": list(conflicting_values),
                "conflict_capsule": dict(conflict_capsule or {}),
                "requires_confirmation": bool(requires_confirmation),
            },
            privacy_scope=privacy_scope,
            tags=tags,
        )
        observation = ObservationRecord.create(
            event_id=event.event_id,
            kind="memory_conflict",
            summary=f"Conflict detected for key {key}.",
            confidence=1.0,
            tags=tags,
        )
        return EventIngestResult(event=event, observations=[observation])

    def ingest_repair_failure(
        self,
        *,
        user_id: str,
        issue: str,
        source: str = "postgen_check",
        session_id: Optional[str] = None,
        memory_keys: Optional[list[str]] = None,
        diagnostics: Optional[dict] = None,
        privacy_scope: ParentMemoryPrivacy = ParentMemoryPrivacy.PRIVATE,
        tags: Optional[list[str]] = None,
    ) -> EventIngestResult:
        event = LegacyEvent.create(
            event_type=LegacyEventType.REPAIR_FAILED,
            source=source,
            user_id=user_id,
            session_id=session_id,
            payload={
                "issue": issue,
                "memory_keys": sorted(set(memory_keys or [])),
                "diagnostics": dict(diagnostics or {}),
            },
            privacy_scope=privacy_scope,
            tags=tags,
        )
        observation = ObservationRecord.create(
            event_id=event.event_id,
            kind="repair_failed",
            summary=_clip(issue),
            confidence=1.0,
            tags=tags,
        )
        return EventIngestResult(event=event, observations=[observation])

    def ingest_stale_memory_candidate(
        self,
        *,
        user_id: str,
        key: str,
        value: str,
        source: str = "memory_audit",
        session_id: Optional[str] = None,
        privacy_scope: ParentMemoryPrivacy = ParentMemoryPrivacy.PRIVATE,
        tags: Optional[list[str]] = None,
        confidence: float = 0.7,
    ) -> EventIngestResult:
        event = LegacyEvent.create(
            event_type=LegacyEventType.STALE_MEMORY_CANDIDATE,
            source=source,
            user_id=user_id,
            session_id=session_id,
            payload={"key": key, "value": value},
            privacy_scope=privacy_scope,
            tags=tags,
        )
        observation = ObservationRecord.create(
            event_id=event.event_id,
            kind="stale_memory_candidate",
            summary=f"Potentially stale memory for key {key}.",
            confidence=confidence,
            tags=tags,
        )
        return EventIngestResult(event=event, observations=[observation])

    def ingest_scheduled_tick(
        self,
        *,
        user_id: str,
        source: str = "scheduler",
        session_id: Optional[str] = None,
        payload: Optional[dict[str, object]] = None,
        privacy_scope: ParentMemoryPrivacy = ParentMemoryPrivacy.PRIVATE,
        tags: Optional[list[str]] = None,
    ) -> EventIngestResult:
        event = LegacyEvent.create(
            event_type=LegacyEventType.SCHEDULED_TICK,
            source=source,
            user_id=user_id,
            session_id=session_id,
            payload=dict(payload or {"kind": "tick"}),
            privacy_scope=privacy_scope,
            tags=tags,
        )
        observation = ObservationRecord.create(
            event_id=event.event_id,
            kind="scheduled_tick",
            summary=f"Scheduled tick from {source}.",
            confidence=1.0,
            tags=tags,
        )
        return EventIngestResult(event=event, observations=[observation])
