from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .legacy_broker import LegacyExecutionBroker
from .legacy_audit import LegacyAuditStore
from .legacy_commit import LegacyCandidateMemoryStore, LegacyCommitEngine, LegacyCommitResult
from .legacy_config import LegacySupervisorConfig
from .legacy_dream_service import DreamRunResult, LegacyDreamService
from .legacy_event_ingest import EventIngestResult, LegacyEventIngestor
from .legacy_planner import LegacyPlanner
from .legacy_policy import LegacyPolicyEngine, PolicyEvaluationResult
from .legacy_runtime_bridge import LegacyRuntimeBridge
from .legacy_scheduler import LegacyScheduler
from .legacy_types import ActionProposal, ExecutionRecord, LegacyEvent
from .parent_memory_spine import ParentMemoryKind, ParentMemorySpine
from .thin_hybrid_runtime import ThinHybridRuntime
from .runtime_config import ExperimentConfig, Arm


@dataclass(frozen=True)
class LegacySupervisorDecision:
    proposals: list[ActionProposal] = field(default_factory=list)
    all_proposals: list[ActionProposal] = field(default_factory=list)
    policy_results: dict[str, PolicyEvaluationResult] = field(default_factory=dict)


@dataclass(frozen=True)
class LegacyMaintenanceResult:
    scheduled_event_ids: list[str] = field(default_factory=list)
    handled_results: list["LegacyEventHandlingResult"] = field(default_factory=list)


@dataclass(frozen=True)
class LegacyEventHandlingResult:
    event_id: str
    decision: LegacySupervisorDecision
    commit_result: LegacyCommitResult
    execution_records: list[ExecutionRecord] = field(default_factory=list)
    pending_approval_ids: list[str] = field(default_factory=list)
    dream_result: Optional[DreamRunResult] = None
    maintenance: Optional[LegacyMaintenanceResult] = None


class LegacySupervisor:
    def __init__(
        self,
        *,
        runtime: Optional[ThinHybridRuntime] = None,
        memory_spine: Optional[ParentMemorySpine] = None,
        config: Optional[LegacySupervisorConfig] = None,
        child_config: Optional[ExperimentConfig] = None,
        arm: Arm = Arm.B_NEUTRAL,
        child_factory=None,
        audit_store: Optional[LegacyAuditStore] = None,
        audit_path: Optional[Path] = None,
    ) -> None:
        self.config = config or LegacySupervisorConfig()
        if runtime is None:
            memory_spine = memory_spine or ParentMemorySpine()
            runtime = ThinHybridRuntime(memory_spine)
        self.runtime = runtime
        self.memory_spine = runtime.memory_spine
        self.ingestor = LegacyEventIngestor()
        self.candidate_store = LegacyCandidateMemoryStore()
        self.commit_engine = LegacyCommitEngine(self.memory_spine, self.candidate_store, self.config)
        self.policy = LegacyPolicyEngine(self.config)
        self.planner = LegacyPlanner(self.config)
        self.runtime_bridge = LegacyRuntimeBridge(child_config, arm=arm, child_factory=child_factory)
        self.broker = LegacyExecutionBroker(self.runtime, runtime_bridge=self.runtime_bridge)
        self.dream_service = LegacyDreamService(self.candidate_store, self.commit_engine, self.config)
        self.audit = audit_store or LegacyAuditStore(audit_path)
        self.scheduler = LegacyScheduler(self.ingestor, self.dream_service)

    def stage(self, ingest_result: EventIngestResult) -> EventIngestResult:
        self.candidate_store.stage_many(ingest_result.candidate_memories)
        return ingest_result

    def evaluate_event(self, event: LegacyEvent) -> LegacySupervisorDecision:
        proposals = self.planner.propose_from_event(
            event,
            candidate_memories=self.candidate_store.list_staged(user_id=event.user_id),
        )
        policy_results = {
            proposal.proposal_id: self.policy.evaluate_proposal(
                proposal,
                evidence_present=bool(proposal.reason),
                already_satisfied=self.audit.has_pending_approval(
                    dedupe_key=proposal.dedupe_key,
                    user_id=proposal.goal.user_id,
                ),
            )
            for proposal in proposals
        }
        allowed = [
            proposal
            for proposal in proposals
            if policy_results[proposal.proposal_id].allowed
        ]
        return LegacySupervisorDecision(
            proposals=allowed,
            all_proposals=proposals,
            policy_results=policy_results,
        )

    def _record_decision(self, event: LegacyEvent, decision: LegacySupervisorDecision) -> list[str]:
        pending_approval_ids: list[str] = []
        for proposal in decision.all_proposals:
            policy_result = decision.policy_results[proposal.proposal_id]
            self.audit.record_proposal(proposal, policy_result, event_id=event.event_id)
            if policy_result.approval_required:
                if self.audit.add_pending_approval(proposal, policy_result):
                    pending_approval_ids.append(proposal.proposal_id)
        return pending_approval_ids

    def handle_ingest_result(
        self,
        ingest_result: EventIngestResult,
        *,
        auto_execute: bool = True,
        commit_candidates: bool = False,
    ) -> LegacyEventHandlingResult:
        self.audit.record_event(ingest_result.event)
        self.stage(ingest_result)
        commit_result = LegacyCommitResult()
        if commit_candidates and ingest_result.candidate_memories:
            commit_result = self.commit_engine.commit_candidates(ingest_result.candidate_memories)
            self.audit.record_commit(
                event_id=ingest_result.event.event_id,
                candidate_ids=[candidate.candidate_id for candidate in ingest_result.candidate_memories],
                result=commit_result,
            )

        decision = self.evaluate_event(ingest_result.event)
        pending_approval_ids = self._record_decision(ingest_result.event, decision)
        execution_records: list[ExecutionRecord] = []
        dream_result: Optional[DreamRunResult] = None

        if auto_execute:
            for proposal in decision.proposals:
                if proposal.execution_mode.value == "dream_run":
                    dream_result = self.dream_service.run_once(user_id=proposal.goal.user_id)
                    if dream_result.executed:
                        self.policy.record_execution(proposal)
                    self.audit.record_dream_run(
                        user_id=proposal.goal.user_id,
                        trigger_event_id=ingest_result.event.event_id,
                        result=dream_result,
                    )
                    continue
                record = self.broker.execute_proposal(proposal)
                if record.status.value == "executed":
                    self.policy.record_execution(proposal)
                self.audit.record_execution(record)
                execution_records.append(record)

        return LegacyEventHandlingResult(
            event_id=ingest_result.event.event_id,
            decision=decision,
            commit_result=commit_result,
            execution_records=execution_records,
            pending_approval_ids=pending_approval_ids,
            dream_result=dream_result,
        )

    def handle_turn_completion(
        self,
        *,
        user_id: str,
        session_id: str,
        candidate_bindings: Optional[dict[str, str]] = None,
        session_summary: Optional[str] = None,
        tags: Optional[list[str]] = None,
        auto_execute: bool = True,
    ) -> LegacyEventHandlingResult:
        ingest_result = self.ingestor.ingest_turn_completion(
            user_id=user_id,
            session_id=session_id,
            candidate_bindings=candidate_bindings,
            session_summary=session_summary,
            tags=tags,
        )
        self.audit.record_event(ingest_result.event)
        self.stage(ingest_result)
        immediate_commit_result = self.commit_engine.commit_candidates_matching(
            ingest_result.candidate_memories,
            allowed_kinds={ParentMemoryKind.BINDING},
        )
        if ingest_result.candidate_memories:
            self.audit.record_commit(
                event_id=ingest_result.event.event_id,
                candidate_ids=[
                    candidate.candidate_id
                    for candidate in ingest_result.candidate_memories
                    if candidate.kind == ParentMemoryKind.BINDING
                ],
                result=immediate_commit_result,
            )

        decision = self.evaluate_event(ingest_result.event)
        pending_approval_ids = self._record_decision(ingest_result.event, decision)
        execution_records: list[ExecutionRecord] = []
        dream_result = None

        if auto_execute:
            for proposal in decision.proposals:
                if proposal.execution_mode.value == "dream_run":
                    dream_result = self.dream_service.run_once(user_id=proposal.goal.user_id)
                    if dream_result.executed:
                        self.policy.record_execution(proposal)
                    self.audit.record_dream_run(
                        user_id=proposal.goal.user_id,
                        trigger_event_id=ingest_result.event.event_id,
                        result=dream_result,
                    )
                    continue
                record = self.broker.execute_proposal(proposal)
                if record.status.value == "executed":
                    self.policy.record_execution(proposal)
                self.audit.record_execution(record)
                execution_records.append(record)

        maintenance = self.run_post_turn_maintenance(user_id=user_id)
        return LegacyEventHandlingResult(
            event_id=ingest_result.event.event_id,
            decision=decision,
            commit_result=immediate_commit_result,
            execution_records=execution_records,
            pending_approval_ids=pending_approval_ids,
            dream_result=dream_result,
            maintenance=maintenance,
        )

    def handle_memory_conflict(
        self,
        *,
        user_id: str,
        key: str,
        conflicting_values: list[str],
        session_id: Optional[str] = None,
        tags: Optional[list[str]] = None,
        auto_execute: bool = True,
    ) -> LegacyEventHandlingResult:
        capsule = self.memory_spine.build_unresolved_conflict_capsule(user_id=user_id, key=key)
        ingest_result = self.ingestor.ingest_memory_conflict(
            user_id=user_id,
            key=key,
            conflicting_values=conflicting_values,
            conflict_capsule=capsule.to_dict() if capsule is not None else None,
            requires_confirmation=bool(capsule is not None),
            session_id=session_id,
            tags=tags,
        )
        return self.handle_ingest_result(ingest_result, auto_execute=auto_execute, commit_candidates=False)

    def handle_repair_failure(
        self,
        *,
        user_id: str,
        issue: str,
        session_id: Optional[str] = None,
        memory_keys: Optional[list[str]] = None,
        diagnostics: Optional[dict] = None,
        tags: Optional[list[str]] = None,
        auto_execute: bool = True,
    ) -> LegacyEventHandlingResult:
        ingest_result = self.ingestor.ingest_repair_failure(
            user_id=user_id,
            issue=issue,
            session_id=session_id,
            memory_keys=memory_keys,
            diagnostics=diagnostics,
            tags=tags,
        )
        return self.handle_ingest_result(ingest_result, auto_execute=auto_execute, commit_candidates=False)

    def run_post_turn_maintenance(self, *, user_id: str) -> LegacyMaintenanceResult:
        scheduled_events = self.scheduler.build_post_turn_events(user_id=user_id)
        handled_results = [
            self.handle_ingest_result(event_result, auto_execute=True, commit_candidates=False)
            for event_result in scheduled_events
        ]
        return LegacyMaintenanceResult(
            scheduled_event_ids=[event_result.event.event_id for event_result in scheduled_events],
            handled_results=handled_results,
        )

    def list_pending_approvals(self, *, user_id: Optional[str] = None) -> list[dict]:
        return self.audit.list_pending_approvals(user_id=user_id)

    def list_unresolved_conflicts(self, *, user_id: str) -> list[dict]:
        return self.memory_spine.list_unresolved_conflict_capsules(user_id)

    def promote_user_correction(
        self,
        *,
        user_id: str,
        key: str,
        corrected_value: str,
        previous_value: Optional[str] = None,
        note: str = "",
        session_id: Optional[str] = None,
    ) -> dict:
        result = self.memory_spine.promote_user_correction(
            user_id=user_id,
            key=key,
            corrected_value=corrected_value,
            previous_value=previous_value,
            source_session_id=session_id,
            tags=["operator_correction"],
        )
        self.audit.record_operator_action(
            action="promote_user_correction",
            payload={
                "user_id": user_id,
                "key": key,
                "corrected_value": corrected_value,
                "previous_value": previous_value,
                "note": note,
            },
        )
        return {
            "superseded": [item.to_dict() for item in result["superseded"]],
            "activated": None if result["activated"] is None else result["activated"].to_dict(),
            "churn": self.memory_spine.get_churn_report(user_id, key=key),
        }

    def resolve_pending_approval(
        self,
        proposal_id: str,
        *,
        approved: bool,
        note: str = "",
        execute: bool = True,
    ) -> Optional[ExecutionRecord]:
        item = self.audit.resolve_pending_approval(proposal_id, approved=approved, note=note)
        self.audit.record_operator_action(
            action="resolve_pending_approval",
            payload={
                "proposal_id": proposal_id,
                "approved": approved,
                "note": note,
                "execute": execute,
            },
        )
        if item is None or not approved or not execute:
            return None
        proposal = ActionProposal.from_dict(dict(item["proposal"]))
        record = self.broker.execute_proposal(proposal)
        if record.status.value == "executed":
            self.policy.record_execution(proposal)
        self.audit.record_execution(record)
        return record

    def run_dream_if_due(self, *, user_id: str) -> DreamRunResult:
        return self.dream_service.run_once(user_id=user_id)
