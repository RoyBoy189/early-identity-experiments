from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Optional

from .legacy_config import LegacySupervisorConfig
from .legacy_types import ActionProposal, LegacyExecutionMode, LegacyGoalType
from .parent_memory_spine import ParentMemoryPrivacy


@dataclass(frozen=True)
class PolicyEvaluationResult:
    allowed: bool
    reasons: list[str] = field(default_factory=list)
    approval_required: bool = False
    cooldown_key: Optional[str] = None


class LegacyBudgetState:
    def __init__(self) -> None:
        self.execution_timestamps: list[float] = []
        self.dream_timestamps: list[float] = []
        self.cooldown_until: dict[str, float] = {}
        self.recent_dedupe: dict[str, float] = {}

    def prune(self, *, now: float, config: LegacySupervisorConfig) -> None:
        window_start = now - config.budgets.window_seconds
        day_start = now - 86400
        self.execution_timestamps = [stamp for stamp in self.execution_timestamps if stamp >= window_start]
        self.dream_timestamps = [stamp for stamp in self.dream_timestamps if stamp >= day_start]
        self.recent_dedupe = {
            key: stamp for key, stamp in self.recent_dedupe.items() if stamp >= window_start
        }
        self.cooldown_until = {
            key: stamp for key, stamp in self.cooldown_until.items() if stamp > now
        }


class LegacyPolicyEngine:
    def __init__(
        self,
        config: Optional[LegacySupervisorConfig] = None,
        budget_state: Optional[LegacyBudgetState] = None,
    ) -> None:
        self.config = config or LegacySupervisorConfig()
        self.budget_state = budget_state or LegacyBudgetState()

    def _cooldown_seconds(self, proposal: ActionProposal) -> int:
        if proposal.execution_mode == LegacyExecutionMode.DREAM_RUN:
            return self.config.cooldowns.dream_cooldown_sec
        if proposal.goal.goal_type == LegacyGoalType.REVIEW_REPAIR_FAILURE:
            return self.config.cooldowns.repair_failure_cooldown_sec
        if proposal.goal.goal_type in {
            LegacyGoalType.RESOLVE_MEMORY_CONFLICT,
            LegacyGoalType.REQUEST_USER_CONFIRMATION,
        }:
            return self.config.cooldowns.memory_conflict_cooldown_sec
        if proposal.goal.goal_type == LegacyGoalType.RETIRE_STALE_MEMORY:
            return self.config.cooldowns.stale_memory_cooldown_sec
        return self.config.cooldowns.default_cooldown_sec

    def evaluate_proposal(
        self,
        proposal: ActionProposal,
        *,
        now: Optional[float] = None,
        evidence_present: bool = True,
        already_satisfied: bool = False,
    ) -> PolicyEvaluationResult:
        timestamp = now if now is not None else time.time()
        self.budget_state.prune(now=timestamp, config=self.config)

        if not self.config.policy.enabled:
            return PolicyEvaluationResult(False, ["feature_disabled"])

        if (
            proposal.privacy_scope == ParentMemoryPrivacy.SHARED
            and not self.config.policy.allow_shared_maintenance
            and proposal.execution_mode != LegacyExecutionMode.REACTIVE_CHILD_RUN
        ):
            return PolicyEvaluationResult(False, ["shared_maintenance_disabled"])

        cooldown_key = proposal.dedupe_key
        if self.budget_state.cooldown_until.get(cooldown_key, 0.0) > timestamp:
            return PolicyEvaluationResult(False, ["cooldown_active"], cooldown_key=cooldown_key)

        if len(self.budget_state.execution_timestamps) >= self.config.budgets.max_actions_per_window:
            return PolicyEvaluationResult(False, ["budget_exhausted"], cooldown_key=cooldown_key)

        if (
            proposal.execution_mode == LegacyExecutionMode.DREAM_RUN
            and len(self.budget_state.dream_timestamps) >= self.config.budgets.max_dream_runs_per_day
        ):
            return PolicyEvaluationResult(False, ["dream_budget_exhausted"], cooldown_key=cooldown_key)

        if already_satisfied or proposal.dedupe_key in self.budget_state.recent_dedupe:
            return PolicyEvaluationResult(False, ["duplicate_or_satisfied"], cooldown_key=cooldown_key)

        if not evidence_present:
            return PolicyEvaluationResult(False, ["missing_evidence"], cooldown_key=cooldown_key)

        if proposal.requires_user_approval or proposal.goal.goal_type in self.config.policy.require_user_approval_for:
            return PolicyEvaluationResult(
                False,
                ["approval_required"],
                approval_required=True,
                cooldown_key=cooldown_key,
            )

        return PolicyEvaluationResult(True, cooldown_key=cooldown_key)

    def record_execution(self, proposal: ActionProposal, *, now: Optional[float] = None) -> None:
        timestamp = now if now is not None else time.time()
        self.budget_state.prune(now=timestamp, config=self.config)
        self.budget_state.execution_timestamps.append(timestamp)
        self.budget_state.recent_dedupe[proposal.dedupe_key] = timestamp
        self.budget_state.cooldown_until[proposal.dedupe_key] = timestamp + self._cooldown_seconds(proposal)
        if proposal.execution_mode == LegacyExecutionMode.DREAM_RUN:
            self.budget_state.dream_timestamps.append(timestamp)
