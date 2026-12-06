from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from .legacy_config import LegacySupervisorConfig
from .legacy_types import CandidateMemory, CandidateMemoryStatus
from .parent_memory_spine import (
    ParentMemoryConflict,
    ParentMemoryItem,
    ParentMemoryKind,
    ParentMemorySpine,
    ParentMemoryVerification,
)


def _now_iso() -> str:
    return datetime.now().isoformat()


@dataclass(frozen=True)
class LegacyCommitResult:
    committed_item_ids: list[str] = field(default_factory=list)
    suppressed_candidate_ids: list[str] = field(default_factory=list)
    suppression_reasons: dict[str, str] = field(default_factory=dict)


class LegacyCandidateMemoryStore:
    def __init__(self) -> None:
        self._candidates: dict[str, CandidateMemory] = {}

    def stage(self, candidate: CandidateMemory) -> CandidateMemory:
        self._candidates[candidate.candidate_id] = candidate
        return candidate

    def stage_many(self, candidates: list[CandidateMemory]) -> list[CandidateMemory]:
        for candidate in candidates:
            self.stage(candidate)
        return candidates

    def get(self, candidate_id: str) -> Optional[CandidateMemory]:
        return self._candidates.get(candidate_id)

    def list_staged(self, *, user_id: Optional[str] = None, limit: Optional[int] = None) -> list[CandidateMemory]:
        items = [
            candidate
            for candidate in self._candidates.values()
            if candidate.status == CandidateMemoryStatus.STAGED
            and (user_id is None or candidate.user_id == user_id)
        ]
        items.sort(key=lambda candidate: candidate.created_at)
        if limit is not None:
            items = items[:limit]
        return items

    def resolve(
        self,
        candidate_id: str,
        *,
        status: CandidateMemoryStatus,
        reason: str,
        committed_item_id: Optional[str] = None,
    ) -> CandidateMemory:
        candidate = self._candidates[candidate_id]
        candidate.status = status
        candidate.resolution_reason = reason
        candidate.committed_item_id = committed_item_id
        candidate.resolved_at = _now_iso()
        return candidate


class LegacyCommitEngine:
    def __init__(
        self,
        memory_spine: ParentMemorySpine,
        candidate_store: LegacyCandidateMemoryStore,
        config: Optional[LegacySupervisorConfig] = None,
    ) -> None:
        self.memory_spine = memory_spine
        self.candidate_store = candidate_store
        self.config = config or LegacySupervisorConfig()

    def _resolve(
        self,
        candidate: CandidateMemory,
        *,
        status: CandidateMemoryStatus,
        reason: str,
        committed_item_id: Optional[str] = None,
    ) -> CandidateMemory:
        return self.candidate_store.resolve(
            candidate.candidate_id,
            status=status,
            reason=reason,
            committed_item_id=committed_item_id,
        )

    def _active_items(self, *, user_id: str, kind: ParentMemoryKind, key: Optional[str] = None) -> list[ParentMemoryItem]:
        items = [
            item
            for item in self.memory_spine._items
            if item.user_id == user_id
            and item.kind == kind
            and not item.retired
            and item.conflict_status != ParentMemoryConflict.RETRACTED
        ]
        if key is not None:
            items = [item for item in items if item.key == key]
        items.sort(key=lambda item: (item.updated_at, item.created_at), reverse=True)
        return items

    def commit_candidate(self, candidate: CandidateMemory) -> tuple[Optional[str], Optional[str]]:
        if candidate.confidence < self.config.commit.min_candidate_confidence:
            self._resolve(candidate, status=CandidateMemoryStatus.SUPPRESSED, reason="below_confidence_floor")
            return None, "below_confidence_floor"

        if candidate.kind == ParentMemoryKind.BINDING:
            existing = self._active_items(user_id=candidate.user_id, kind=ParentMemoryKind.BINDING, key=candidate.key)
            for item in existing:
                if item.value == candidate.value:
                    refreshed = self.memory_spine.upsert_binding(
                        user_id=candidate.user_id,
                        key=candidate.key,
                        value=candidate.value,
                        verification=candidate.verification_status,
                        privacy=candidate.privacy,
                        confidence=max(item.confidence, candidate.confidence),
                        tags=sorted(set(item.tags) | set(candidate.tags)),
                        source_session_id=candidate.source_session_id,
                    )
                    self._resolve(
                        candidate,
                        status=CandidateMemoryStatus.COMMITTED,
                        reason="matched_existing_binding",
                        committed_item_id=refreshed.id,
                    )
                    return refreshed.id, None

            if self.config.commit.reject_inferred_conflict_with_verified:
                for item in existing:
                    if (
                        item.value != candidate.value
                        and item.verification != ParentMemoryVerification.INFERRED
                        and candidate.verification_status == ParentMemoryVerification.INFERRED
                        and candidate.confidence <= item.confidence
                    ):
                        self._resolve(
                            candidate,
                            status=CandidateMemoryStatus.SUPPRESSED,
                            reason="conflicts_with_verified_binding",
                        )
                        return None, "conflicts_with_verified_binding"

            created = self.memory_spine.upsert_binding(
                user_id=candidate.user_id,
                key=candidate.key,
                value=candidate.value,
                verification=candidate.verification_status,
                privacy=candidate.privacy,
                confidence=candidate.confidence,
                tags=candidate.tags,
                source_session_id=candidate.source_session_id,
            )
            self._resolve(
                candidate,
                status=CandidateMemoryStatus.COMMITTED,
                reason="committed_binding",
                committed_item_id=created.id,
            )
            return created.id, None

        if candidate.kind == ParentMemoryKind.SESSION_SUMMARY:
            if not candidate.source_session_id:
                self._resolve(
                    candidate,
                    status=CandidateMemoryStatus.SUPPRESSED,
                    reason="missing_source_session",
                )
                return None, "missing_source_session"
            existing = self._active_items(user_id=candidate.user_id, kind=ParentMemoryKind.SESSION_SUMMARY)
            for item in existing:
                if item.source_session_id == candidate.source_session_id and item.value == candidate.value:
                    self._resolve(
                        candidate,
                        status=CandidateMemoryStatus.COMMITTED,
                        reason="matched_existing_summary",
                        committed_item_id=item.id,
                    )
                    return item.id, None
            created = self.memory_spine.record_session_summary(
                user_id=candidate.user_id,
                session_id=candidate.source_session_id,
                summary=candidate.value,
                tags=candidate.tags,
                verification=candidate.verification_status,
                privacy=candidate.privacy,
                confidence=candidate.confidence,
            )
            self._resolve(
                candidate,
                status=CandidateMemoryStatus.COMMITTED,
                reason="committed_session_summary",
                committed_item_id=created.id,
            )
            return created.id, None

        self._resolve(candidate, status=CandidateMemoryStatus.SUPPRESSED, reason="unsupported_candidate_kind")
        return None, "unsupported_candidate_kind"

    def commit_candidates(self, candidates: list[CandidateMemory]) -> LegacyCommitResult:
        committed_item_ids: list[str] = []
        suppressed_candidate_ids: list[str] = []
        suppression_reasons: dict[str, str] = {}
        for candidate in candidates:
            item_id, reason = self.commit_candidate(candidate)
            if item_id is not None:
                committed_item_ids.append(item_id)
            else:
                suppressed_candidate_ids.append(candidate.candidate_id)
                if reason is not None:
                    suppression_reasons[candidate.candidate_id] = reason
        return LegacyCommitResult(
            committed_item_ids=committed_item_ids,
            suppressed_candidate_ids=suppressed_candidate_ids,
            suppression_reasons=suppression_reasons,
        )

    def commit_candidates_matching(
        self,
        candidates: list[CandidateMemory],
        *,
        allowed_kinds: Optional[set[ParentMemoryKind]] = None,
    ) -> LegacyCommitResult:
        if allowed_kinds is None:
            return self.commit_candidates(candidates)
        return self.commit_candidates([candidate for candidate in candidates if candidate.kind in allowed_kinds])

    def commit_staged(self, *, user_id: Optional[str] = None, limit: Optional[int] = None) -> LegacyCommitResult:
        return self.commit_candidates(self.candidate_store.list_staged(user_id=user_id, limit=limit))
