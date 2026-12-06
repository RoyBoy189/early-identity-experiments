from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .parent_memory_spine import (
    ParentMemoryPrivacy,
    ResolvedMemoryView,
    ParentMemorySpine,
    ParentMemoryVerification,
    ParentSessionRecord,
)


class ThinHybridRuntimeError(RuntimeError):
    pass


@dataclass(frozen=True)
class ChildSessionEnvelope:
    session_id: str
    user_id: str
    purpose: str
    visible_keys: list[str]
    pre_turn_memory_ops: list[tuple[str, str, str]]
    retrieved_snapshot: dict[str, str]
    privacy: ParentMemoryPrivacy
    resolution_mode: str
    resolved_view: Optional[ResolvedMemoryView] = None


class ThinHybridRuntime:
    """
    Thin bridge between the Mari runtime loop and a persistent parent memory spine.

    The parent owns durable memory. Child sessions stay disposable and receive only
    a materialized slice of that memory as pre-turn writes.
    """

    def __init__(self, memory_spine: ParentMemorySpine):
        self.memory_spine = memory_spine

    def _normalize_keys(self, keys: list[str]) -> list[str]:
        normalized: list[str] = []
        seen: set[str] = set()
        for key in keys:
            cleaned = key.strip()
            if not cleaned:
                raise ThinHybridRuntimeError("Memory keys must be non-empty strings")
            if cleaned in seen:
                continue
            seen.add(cleaned)
            normalized.append(cleaned)
        return normalized

    def _validate_stable_bindings(self, stable_bindings: dict[str, str]) -> dict[str, str]:
        validated: dict[str, str] = {}
        for key, value in stable_bindings.items():
            cleaned = key.strip()
            if not cleaned:
                raise ThinHybridRuntimeError("Stable binding keys must be non-empty strings")
            validated[cleaned] = value
        return validated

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
        return self.memory_spine.upsert_binding(
            user_id=user_id,
            key=key,
            value=value,
            verification=verification,
            privacy=privacy,
            confidence=confidence,
            tags=tags,
        )

    def open_child_session(
        self,
        *,
        user_id: str,
        purpose: str,
        visible_keys: list[str],
        privacy: ParentMemoryPrivacy = ParentMemoryPrivacy.PRIVATE,
        tags: Optional[list[str]] = None,
        resolution_mode: str = "active_only",
    ) -> ChildSessionEnvelope:
        normalized_keys = self._normalize_keys(visible_keys)
        session: ParentSessionRecord = self.memory_spine.open_session(
            user_id=user_id,
            purpose=purpose,
            visible_keys=normalized_keys,
            privacy=privacy,
            tags=tags,
        )
        resolved_view = None
        if resolution_mode == "conflict_aware":
            resolved_view = self.memory_spine.resolve_memory_view(
                user_id=user_id,
                visible_keys=normalized_keys,
                include_private=(privacy == ParentMemoryPrivacy.PRIVATE),
                include_resolution_notes=True,
                materialize_resolution_notes=False,
            )
            pre_turn_memory_ops = list(resolved_view.pre_turn_memory_ops)
            snapshot = dict(resolved_view.materialized_snapshot)
        else:
            pre_turn_memory_ops = self.memory_spine.materialize_pre_turn_memory_ops(
                user_id=user_id,
                visible_keys=normalized_keys,
                include_private=(privacy == ParentMemoryPrivacy.PRIVATE),
                resolution_mode=resolution_mode,
            )
            snapshot = {key: value for _, key, value in pre_turn_memory_ops}
        return ChildSessionEnvelope(
            session_id=session.session_id,
            user_id=user_id,
            purpose=purpose,
            visible_keys=normalized_keys,
            pre_turn_memory_ops=pre_turn_memory_ops,
            retrieved_snapshot=snapshot,
            privacy=privacy,
            resolution_mode=resolution_mode,
            resolved_view=resolved_view,
        )

    def persist_completed_task(
        self,
        *,
        user_id: str,
        session_id: str,
        stable_bindings: Optional[dict[str, str]] = None,
        session_summary: Optional[str] = None,
        verification: ParentMemoryVerification = ParentMemoryVerification.PARENT_VERIFIED,
        privacy: ParentMemoryPrivacy = ParentMemoryPrivacy.PRIVATE,
        tags: Optional[list[str]] = None,
    ) -> dict:
        try:
            session = self.memory_spine.require_open_session(session_id, user_id=user_id)
        except (KeyError, ValueError) as exc:
            raise ThinHybridRuntimeError(str(exc)) from exc

        validated_bindings = self._validate_stable_bindings(stable_bindings or {})
        persisted = {"bindings": [], "session_summary": None}
        for key, value in validated_bindings.items():
            item = self.memory_spine.upsert_binding(
                user_id=user_id,
                key=key,
                value=value,
                verification=verification,
                privacy=privacy,
                confidence=0.85,
                tags=tags,
                source_session_id=session_id,
            )
            persisted["bindings"].append(item.to_dict())
        if session_summary:
            if session.user_id != user_id:
                raise ThinHybridRuntimeError(f"Session {session_id} does not belong to user {user_id}")
            item = self.memory_spine.record_session_summary(
                user_id=user_id,
                session_id=session_id,
                summary=session_summary,
                tags=tags,
                verification=verification,
                privacy=privacy,
                confidence=0.8,
            )
            persisted["session_summary"] = item.to_dict()
        return persisted

    def close_child_session(self, session_id: str) -> dict:
        session = self.memory_spine.get_session(session_id)
        if session is None:
            raise ThinHybridRuntimeError(f"Unknown parent session: {session_id}")
        session = self.memory_spine.close_session(session_id)
        return {
            "session_id": session.session_id,
            "status": session.status,
            "closed_at": session.closed_at,
            "active_session_count": self.memory_spine.active_session_count,
        }
