from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Optional

from .legacy_commit import LegacyCandidateMemoryStore, LegacyCommitEngine, LegacyCommitResult
from .legacy_config import LegacySupervisorConfig
from .legacy_types import (
    ActionProposal,
    CandidateMemory,
    CandidateMemoryStatus,
    LegacyExecutionMode,
    LegacyGoal,
    LegacyGoalType,
)
from .parent_memory_spine import (
    ParentMemoryKind,
    ParentMemoryPrivacy,
    ParentMemoryVerification,
    RECENT_SESSION_SUMMARY_KEY,
)


@dataclass(frozen=True)
class DreamRunResult:
    executed: bool
    summary: str
    commit_result: LegacyCommitResult
    merged_candidate_ids: list[str] = field(default_factory=list)
    skipped_reason: Optional[str] = None
    summary_binding_item_id: Optional[str] = None
    summary_binding_text: Optional[str] = None


class LegacyDreamService:
    def __init__(
        self,
        candidate_store: LegacyCandidateMemoryStore,
        commit_engine: LegacyCommitEngine,
        config: Optional[LegacySupervisorConfig] = None,
    ) -> None:
        self.candidate_store = candidate_store
        self.commit_engine = commit_engine
        self.config = config or LegacySupervisorConfig()
        self._last_run_at_by_user: dict[str, float] = {}

    def _defer_reason(self, candidate: CandidateMemory) -> Optional[str]:
        if candidate.kind != ParentMemoryKind.BINDING:
            return None
        capsule = self.commit_engine.memory_spine.build_unresolved_conflict_capsule(
            user_id=candidate.user_id,
            key=candidate.key,
        )
        if capsule is not None:
            return "dream_unresolved_conflict"
        churn = self.commit_engine.memory_spine.get_churn_report(candidate.user_id, key=candidate.key)
        if churn:
            record = churn[0]
            if (
                bool(record.get("unstable"))
                and candidate.verification_status == ParentMemoryVerification.INFERRED
            ):
                return "dream_high_churn_deferred"
        return None

    def _merge_candidates(self, candidates: list[CandidateMemory]) -> tuple[list[CandidateMemory], list[str]]:
        merged: dict[tuple[str, str, str, str], CandidateMemory] = {}
        suppressed_ids: list[str] = []
        for candidate in candidates:
            key = (
                candidate.kind.value,
                candidate.key,
                candidate.value,
                candidate.privacy.value,
            )
            current = merged.get(key)
            if current is None:
                merged[key] = candidate
                continue
            current.confidence = max(current.confidence, candidate.confidence)
            current.evidence = sorted(set(current.evidence) | set(candidate.evidence))
            current.tags = sorted(set(current.tags) | set(candidate.tags))
            suppressed_ids.append(candidate.candidate_id)
            self.candidate_store.resolve(
                candidate.candidate_id,
                status=CandidateMemoryStatus.SUPPRESSED,
                reason=f"merged_into:{current.candidate_id}",
            )
        return list(merged.values()), suppressed_ids

    def _refresh_recent_summary_binding(self, *, user_id: str) -> tuple[Optional[str], Optional[str]]:
        summary_text = self.commit_engine.memory_spine.build_recent_session_summary(
            user_id,
            limit=self.config.dream.summary_window,
            max_words=self.config.dream.summary_max_words,
        )
        if not summary_text:
            return None, None
        item = self.commit_engine.memory_spine.upsert_binding(
            user_id=user_id,
            key=RECENT_SESSION_SUMMARY_KEY,
            value=summary_text,
            verification=ParentMemoryVerification.PARENT_VERIFIED,
            privacy=ParentMemoryPrivacy.PRIVATE,
            confidence=0.82,
            tags=["dream", "recent_session_summary"],
        )
        return item.id, summary_text

    def is_due(self, *, user_id: str, now: Optional[float] = None) -> bool:
        if not self.config.dream.enabled:
            return False
        staged = self.candidate_store.list_staged(user_id=user_id)
        if len(staged) < self.config.dream.min_staged_candidates:
            return False
        timestamp = now if now is not None else time.time()
        last_run = self._last_run_at_by_user.get(user_id, 0.0)
        return (timestamp - last_run) >= self.config.dream.cooldown_sec

    def build_proposal(self, *, user_id: str, source_event_id: str) -> Optional[ActionProposal]:
        staged = self.candidate_store.list_staged(user_id=user_id)
        if len(staged) < self.config.dream.min_staged_candidates:
            return None
        goal = LegacyGoal.create(
            goal_type=LegacyGoalType.CONSOLIDATE_MEMORY,
            user_id=user_id,
            summary="Run bounded dream consolidation",
            priority=40,
            source_event_id=source_event_id,
            required_memory_keys=sorted({candidate.key for candidate in staged}),
        )
        return ActionProposal.create(
            goal=goal,
            trigger_event_ids=[source_event_id],
            reason="Dream service has enough staged candidate evidence to consolidate.",
            priority=40,
            execution_mode=LegacyExecutionMode.DREAM_RUN,
            required_memory_keys=goal.required_memory_keys,
            privacy_scope=ParentMemoryPrivacy.PRIVATE,
        )

    def run_once(self, *, user_id: str, now: Optional[float] = None) -> DreamRunResult:
        timestamp = now if now is not None else time.time()
        if not self.config.dream.enabled:
            return DreamRunResult(
                executed=False,
                skipped_reason="dream_disabled",
                summary="Dream service is disabled.",
                commit_result=LegacyCommitResult(),
            )
        if not self.is_due(user_id=user_id, now=timestamp):
            return DreamRunResult(
                executed=False,
                skipped_reason="dream_not_due",
                summary="Dream service was not due.",
                commit_result=LegacyCommitResult(),
            )

        staged = self.candidate_store.list_staged(
            user_id=user_id,
            limit=self.config.dream.max_candidates_per_run,
        )
        merged, merged_away = self._merge_candidates(staged)
        committed_item_ids: list[str] = []
        suppressed_candidate_ids = list(merged_away)
        suppression_reasons: dict[str, str] = {
            candidate_id: "merged_duplicate" for candidate_id in merged_away
        }
        deferred_keys: list[str] = []
        for candidate in merged:
            defer_reason = self._defer_reason(candidate)
            if defer_reason is not None:
                self.candidate_store.resolve(
                    candidate.candidate_id,
                    status=CandidateMemoryStatus.SUPPRESSED,
                    reason=defer_reason,
                )
                suppressed_candidate_ids.append(candidate.candidate_id)
                suppression_reasons[candidate.candidate_id] = defer_reason
                deferred_keys.append(candidate.key)
                continue
            item_id, reason = self.commit_engine.commit_candidate(candidate)
            if item_id is not None:
                committed_item_ids.append(item_id)
            else:
                suppressed_candidate_ids.append(candidate.candidate_id)
                if reason is not None:
                    suppression_reasons[candidate.candidate_id] = reason

        summary_binding_item_id = None
        summary_binding_text = None
        if any(candidate.kind == ParentMemoryKind.SESSION_SUMMARY for candidate in merged):
            summary_binding_item_id, summary_binding_text = self._refresh_recent_summary_binding(user_id=user_id)
            if summary_binding_item_id is not None:
                committed_item_ids.append(summary_binding_item_id)

        self._last_run_at_by_user[user_id] = timestamp
        churn_attention = [
            record["key"]
            for record in self.commit_engine.memory_spine.get_churn_report(user_id)
            if record.get("unstable")
        ][: self.config.dream.conflict_summary_max_keys]
        commit_result = LegacyCommitResult(
            committed_item_ids=committed_item_ids,
            suppressed_candidate_ids=suppressed_candidate_ids,
            suppression_reasons=suppression_reasons,
        )
        summary = (
            f"Dream consolidated {len(staged)} staged candidates into "
            f"{len(committed_item_ids)} durable items."
        )
        if deferred_keys:
            summary += f" Deferred unstable keys: {', '.join(sorted(set(deferred_keys))[:3])}."
        if churn_attention:
            summary += f" Churn attention: {', '.join(churn_attention)}."
        return DreamRunResult(
            executed=True,
            summary=summary,
            commit_result=commit_result,
            merged_candidate_ids=[candidate.candidate_id for candidate in merged],
            summary_binding_item_id=summary_binding_item_id,
            summary_binding_text=summary_binding_text,
        )
