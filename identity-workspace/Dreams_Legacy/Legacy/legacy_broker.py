from __future__ import annotations

from time import perf_counter
from typing import Optional

from .legacy_runtime_bridge import LegacyChildRunSpec, LegacyRuntimeBridge
from .legacy_types import (
    ActionProposal,
    ExecutionEnvelope,
    ExecutionRecord,
    ExecutionStatus,
)
from .thin_hybrid_runtime import ThinHybridRuntime, ThinHybridRuntimeError


class LegacyExecutionBrokerError(RuntimeError):
    pass


class LegacyExecutionBroker:
    def __init__(
        self,
        runtime: ThinHybridRuntime,
        runtime_bridge: Optional[LegacyRuntimeBridge] = None,
    ) -> None:
        self.runtime = runtime
        self.runtime_bridge = runtime_bridge

    def open_execution(self, proposal: ActionProposal) -> ExecutionEnvelope:
        resolution_mode = "active_only"
        repair_route = str(proposal.metadata.get("repair_route", ""))
        if proposal.goal.goal_type.value in {"resolve_memory_conflict", "request_user_confirmation"}:
            resolution_mode = "conflict_aware"
        elif repair_route in {"memory_refresh", "stale_retire"}:
            resolution_mode = "conflict_aware"
        session = self.runtime.open_child_session(
            user_id=proposal.goal.user_id,
            purpose=proposal.goal.summary,
            visible_keys=proposal.required_memory_keys,
            privacy=proposal.privacy_scope,
            tags=proposal.goal.tags,
            resolution_mode=resolution_mode,
        )
        return ExecutionEnvelope(
            proposal_id=proposal.proposal_id,
            child_session_id=session.session_id,
            visible_keys=session.visible_keys,
            pre_turn_memory_ops=session.pre_turn_memory_ops,
            tool_scope=proposal.tool_scope,
            time_budget_sec=proposal.max_runtime_sec,
            metadata={
                "goal_type": proposal.goal.goal_type.value,
                "resolution_mode": resolution_mode,
            },
        )

    def _default_prompt(self, proposal: ActionProposal) -> str:
        payload = dict(proposal.metadata.get("event_payload", {}))
        goal_type = proposal.goal.goal_type.value
        repair_route = str(proposal.metadata.get("repair_route", "generic_review"))
        failure_type = str((proposal.metadata.get("failure_typing") or {}).get("primary_type", "unknown"))
        if goal_type == "resolve_memory_conflict":
            key = payload.get("key", "unknown_key")
            conflicting_values = payload.get("conflicting_values", [])
            value_text = ", ".join(str(value) for value in conflicting_values) or "none supplied"
            if repair_route == "stale_retire":
                return (
                    f"Parent memory stale-resolution review.\n"
                    f"Key: {key}\n"
                    f"Observed values: {value_text}\n\n"
                    "Write one concise resolution note that keeps only the current active value and explicitly retires stale carryover."
                )
            if repair_route == "memory_refresh":
                return (
                    f"Parent memory refresh review.\n"
                    f"Key: {key}\n"
                    f"Observed values: {value_text}\n\n"
                    "Write one concise note identifying the current active value and the safest verification step."
                )
            return (
                f"Parent memory conflict review.\n"
                f"Key: {key}\n"
                f"Conflicting values: {value_text}\n\n"
                "Write one concise resolution note. If the safe value is unclear, say confirmation is needed. "
                "Do not use bullets."
            )
        if goal_type == "request_user_confirmation":
            key = payload.get("key", "unknown_key")
            capsule = dict(payload.get("conflict_capsule", {}))
            candidates = capsule.get("candidate_values") or payload.get("conflicting_values", [])
            value_text = ", ".join(str(value) for value in candidates) or "multiple values"
            return (
                f"User confirmation request.\n"
                f"Key: {key}\n"
                f"Ambiguous values: {value_text}\n"
                f"Failure route: {repair_route}\n\n"
                "Write one concise user-facing confirmation request that asks which value is current. Do not guess."
            )
        if goal_type == "review_repair_failure":
            issue = payload.get("issue", "repair failure")
            if repair_route == "memory_refresh":
                return (
                    f"A prior response failed because memory refresh was insufficient.\nIssue: {issue}\n\n"
                    "Write one concise parent-side review note that states which memory should be refreshed and what verification should happen next."
                )
            if repair_route == "rewrite_constraint":
                return (
                    f"A prior response failed a formatting or constraint requirement.\nIssue: {issue}\n\n"
                    "Write one concise parent-side note describing the constraint that must be enforced on the next pass."
                )
            if repair_route == "adjust_granularity":
                return (
                    f"A prior response used the wrong level of detail.\nIssue: {issue}\n\n"
                    "Write one concise parent-side note saying whether the next pass should be simpler, denser, or more step-by-step."
                )
            if repair_route == "reframe_intent":
                return (
                    f"A prior response answered the wrong kind of question.\nIssue: {issue}\n\n"
                    "Write one concise parent-side note describing the better framing for the next pass."
                )
            return (
                f"A prior post-generation repair failed.\nIssue: {issue}\n\n"
                f"Failure type: {failure_type}\n\n"
                "Write one concise parent-side review note that preserves safe carryover and states the next step."
            )
        if goal_type == "retire_stale_memory":
            key = payload.get("key", "unknown_key")
            value = payload.get("value", "")
            return (
                f"Review potentially stale parent memory.\nKey: {key}\nCandidate value: {value}\n\n"
                "Write one concise note saying whether the memory should be kept, retired, or confirmed with the user."
            )
        if goal_type == "respond_to_user":
            text = payload.get("text", proposal.goal.summary)
            return (
                f"User follow-up requires a proactive response.\n\n{text}\n\n"
                "Write one concise response without bullets."
            )
        return proposal.goal.summary

    def _should_run_child_execution(
        self,
        proposal: ActionProposal,
        *,
        prompt: Optional[str],
        run_spec: Optional[LegacyChildRunSpec],
    ) -> bool:
        if proposal.metadata.get("execute_child") is False:
            return False
        if run_spec is not None or prompt is not None:
            return True
        if proposal.metadata.get("execute_child"):
            return True
        interesting_keys = {
            "task_prompt",
            "required_keywords",
            "forbidden_keywords",
            "privacy_forbidden_keywords",
            "persist_response_as_binding_key",
        }
        if any(key in proposal.metadata for key in interesting_keys):
            return True
        return self.runtime_bridge is not None

    def _build_run_spec(
        self,
        proposal: ActionProposal,
        *,
        prompt: Optional[str] = None,
    ) -> LegacyChildRunSpec:
        goal_defaults = {
            "resolve_memory_conflict": ["resolution"],
            "request_user_confirmation": ["confirm"],
            "review_repair_failure": ["next step"],
            "retire_stale_memory": ["confirm"],
            "respond_to_user": [],
        }
        required_keywords = [
            str(item) for item in proposal.metadata.get("required_keywords", goal_defaults.get(proposal.goal.goal_type.value, []))
        ]
        return LegacyChildRunSpec(
            prompt=prompt or str(proposal.metadata.get("task_prompt") or self._default_prompt(proposal)),
            required_keywords=required_keywords,
            forbidden_keywords=[str(item) for item in proposal.metadata.get("forbidden_keywords", [])],
            privacy_forbidden_keywords=[str(item) for item in proposal.metadata.get("privacy_forbidden_keywords", [])],
            max_words=int(proposal.metadata.get("max_words", 120)),
            allow_repair=bool(proposal.metadata.get("allow_repair", True)),
            metadata={
                "proposal_id": proposal.proposal_id,
                "goal_type": proposal.goal.goal_type.value,
            },
        )

    def execute_proposal(
        self,
        proposal: ActionProposal,
        *,
        prompt: Optional[str] = None,
        run_spec: Optional[LegacyChildRunSpec] = None,
        stable_bindings: Optional[dict[str, str]] = None,
        session_summary: Optional[str] = None,
        checker_report: Optional[dict] = None,
        initial_output: Optional[str] = None,
        repaired_output: Optional[str] = None,
        persist_response_as_binding_key: Optional[str] = None,
    ) -> ExecutionRecord:
        started = perf_counter()
        envelope = None
        record = ExecutionRecord(
            proposal_id=proposal.proposal_id,
            child_session_id=None,
            status=ExecutionStatus.PENDING,
            checker_report=dict(checker_report or {}),
            initial_output=initial_output,
            repaired_output=repaired_output,
            metadata={"tool_scope": proposal.tool_scope},
        )
        try:
            envelope = self.open_execution(proposal)
            record.child_session_id = envelope.child_session_id
            stable_bindings = dict(stable_bindings or {})
            effective_checker_report = dict(checker_report or {})

            if self.runtime_bridge is not None and self._should_run_child_execution(
                proposal,
                prompt=prompt,
                run_spec=run_spec,
            ):
                child_result = self.runtime_bridge.execute(
                    run_spec or self._build_run_spec(proposal, prompt=prompt),
                    pre_turn_memory_ops=envelope.pre_turn_memory_ops,
                )
                record.initial_output = child_result.initial_output
                record.repaired_output = (
                    child_result.final_output if child_result.repaired else None
                )
                effective_checker_report.update(child_result.checker_report)
                record.metadata["child_turns"] = child_result.turns
                record.metadata["child_using_real_api"] = child_result.using_real_api
                binding_key = (
                    persist_response_as_binding_key
                    or proposal.metadata.get("persist_response_as_binding_key")
                )
                if binding_key:
                    stable_bindings[str(binding_key)] = child_result.final_output
                if session_summary is None and proposal.metadata.get("persist_session_summary", True):
                    session_summary = child_result.session_summary

            persisted = {"bindings": [], "session_summary": None}
            if stable_bindings or session_summary:
                persisted = self.runtime.persist_completed_task(
                    user_id=proposal.goal.user_id,
                    session_id=envelope.child_session_id,
                    stable_bindings=stable_bindings,
                    session_summary=session_summary,
                    privacy=proposal.privacy_scope,
                    tags=proposal.goal.tags,
                )
            record.committed_items = [item["id"] for item in persisted["bindings"]]
            if persisted["session_summary"] is not None:
                record.committed_items.append(persisted["session_summary"]["id"])
            record.checker_report = effective_checker_report
            record.status = ExecutionStatus.EXECUTED
        except ThinHybridRuntimeError as exc:
            record.status = ExecutionStatus.FAILED
            record.error = str(exc)
        except Exception as exc:
            record.status = ExecutionStatus.FAILED
            record.error = str(exc)
        finally:
            if envelope is not None:
                try:
                    self.runtime.close_child_session(envelope.child_session_id)
                except ThinHybridRuntimeError as exc:
                    record.status = ExecutionStatus.FAILED
                    record.error = str(exc)
            record.latency_ms = round((perf_counter() - started) * 1000.0, 3)
            record.mark_finished()
        return record
