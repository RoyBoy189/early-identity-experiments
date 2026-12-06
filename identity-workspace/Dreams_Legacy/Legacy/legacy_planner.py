from __future__ import annotations

from typing import Optional

from .legacy_config import LegacySupervisorConfig
from .legacy_failure_typing import classify_failure, suggest_repair_route
from .legacy_types import (
    ActionProposal,
    CandidateMemory,
    LegacyEvent,
    LegacyEventType,
    LegacyExecutionMode,
    LegacyGoal,
    LegacyGoalType,
    ObservationRecord,
)


class LegacyPlanner:
    def __init__(self, config: Optional[LegacySupervisorConfig] = None) -> None:
        self.config = config or LegacySupervisorConfig()

    def _proposal(
        self,
        *,
        event: LegacyEvent,
        goal_type: LegacyGoalType,
        summary: str,
        reason: str,
        priority: int,
        execution_mode: LegacyExecutionMode,
        required_memory_keys: Optional[list[str]] = None,
        requires_user_approval: bool = False,
    ) -> ActionProposal:
        goal = LegacyGoal.create(
            goal_type=goal_type,
            user_id=event.user_id,
            summary=summary,
            priority=priority,
            source_event_id=event.event_id,
            required_memory_keys=required_memory_keys,
            tags=event.tags,
        )
        return ActionProposal.create(
            goal=goal,
            trigger_event_ids=[event.event_id],
            reason=reason,
            priority=priority,
            execution_mode=execution_mode,
            required_memory_keys=required_memory_keys,
            tool_scope=list(self.config.planner.default_tool_scope),
            max_runtime_sec=self.config.planner.default_time_budget_sec,
            retry_budget=self.config.planner.default_retry_budget,
            requires_user_approval=requires_user_approval,
            privacy_scope=event.privacy_scope,
            metadata={
                "event_type": event.event_type.value,
                "event_payload": dict(event.payload),
                "event_source": event.source,
            },
        )

    def propose_from_event(
        self,
        event: LegacyEvent,
        *,
        observations: Optional[list[ObservationRecord]] = None,
        candidate_memories: Optional[list[CandidateMemory]] = None,
    ) -> list[ActionProposal]:
        del observations
        proposals: list[ActionProposal] = []
        candidate_memories = list(candidate_memories or [])
        failure_typing = classify_failure(event)
        repair_route = suggest_repair_route(failure_typing, event)

        if event.event_type == LegacyEventType.MEMORY_CONFLICT:
            key = str(event.payload.get("key", "memory_conflict"))
            proposals.append(
                self._proposal(
                    event=event,
                    goal_type=(
                        LegacyGoalType.REQUEST_USER_CONFIRMATION
                        if event.payload.get("requires_confirmation")
                        else LegacyGoalType.RESOLVE_MEMORY_CONFLICT
                    ),
                    summary=(
                        f"Request confirmation for {key}"
                        if event.payload.get("requires_confirmation")
                        else f"Resolve memory conflict for {key}"
                    ),
                    reason="Conflict was detected in durable parent memory.",
                    priority=95 if event.payload.get("requires_confirmation") else 90,
                    execution_mode=(
                        LegacyExecutionMode.REACTIVE_CHILD_RUN
                        if event.payload.get("requires_confirmation")
                        else LegacyExecutionMode.MAINTENANCE_CHILD_RUN
                    ),
                    required_memory_keys=[key],
                    requires_user_approval=bool(event.payload.get("requires_confirmation")),
                )
            )
        elif event.event_type == LegacyEventType.REPAIR_FAILED:
            memory_keys = [str(key) for key in event.payload.get("memory_keys", [])]
            proposals.append(
                self._proposal(
                    event=event,
                    goal_type=LegacyGoalType.REVIEW_REPAIR_FAILURE,
                    summary="Review unresolved repair failure",
                    reason="Post-generation repair failed and needs parent-side review.",
                    priority=80,
                    execution_mode=LegacyExecutionMode.MAINTENANCE_CHILD_RUN,
                    required_memory_keys=memory_keys,
                    requires_user_approval=True,
                )
            )
        elif event.event_type == LegacyEventType.STALE_MEMORY_CANDIDATE:
            key = str(event.payload.get("key", "stale_memory"))
            proposals.append(
                self._proposal(
                    event=event,
                    goal_type=LegacyGoalType.RETIRE_STALE_MEMORY,
                    summary=f"Review stale memory candidate for {key}",
                    reason="A stale-memory candidate was surfaced by an audit path.",
                    priority=60,
                    execution_mode=LegacyExecutionMode.MAINTENANCE_CHILD_RUN,
                    required_memory_keys=[key],
                )
            )
        elif event.event_type == LegacyEventType.SCHEDULED_TICK:
            if event.payload.get("kind") == "dream" or event.payload.get("dream_due", False):
                keys = sorted({candidate.key for candidate in candidate_memories})
                proposals.append(
                    self._proposal(
                        event=event,
                        goal_type=LegacyGoalType.CONSOLIDATE_MEMORY,
                        summary="Run bounded dream consolidation",
                        reason="Scheduled maintenance tick indicates a dream pass is due.",
                        priority=40,
                        execution_mode=LegacyExecutionMode.DREAM_RUN,
                        required_memory_keys=keys,
                    )
                )
        elif event.event_type == LegacyEventType.USER_MESSAGE:
            if self.config.planner.allow_user_message_proposals and event.payload.get("requires_followup"):
                proposal = self._proposal(
                    event=event,
                    goal_type=LegacyGoalType.RESPOND_TO_USER,
                    summary="Handle proactive user-facing followup",
                    reason="User event was tagged as needing proactive followup.",
                    priority=70,
                    execution_mode=LegacyExecutionMode.REACTIVE_CHILD_RUN,
                )
                proposal.metadata["task_prompt"] = str(event.payload.get("followup_prompt") or event.payload.get("text", ""))
                proposal.metadata["required_keywords"] = [
                    str(item) for item in event.payload.get("required_keywords", [])
                ]
                proposal.metadata["forbidden_keywords"] = [
                    str(item) for item in event.payload.get("forbidden_keywords", [])
                ]
                proposals.append(proposal)

        for proposal in proposals:
            proposal.metadata["failure_typing"] = failure_typing.to_dict()
            proposal.metadata["repair_route"] = repair_route
            if proposal.goal.goal_type == LegacyGoalType.REQUEST_USER_CONFIRMATION:
                proposal.metadata["persist_session_summary"] = False
                proposal.metadata["required_keywords"] = ["confirm"]
        return proposals
