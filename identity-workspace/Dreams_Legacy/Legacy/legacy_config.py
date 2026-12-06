from __future__ import annotations

from dataclasses import dataclass, field

from .legacy_types import LegacyGoalType


@dataclass(frozen=True)
class LegacyBudgetConfig:
    max_actions_per_window: int = 6
    window_seconds: int = 900
    max_dream_runs_per_day: int = 6


@dataclass(frozen=True)
class LegacyCooldownConfig:
    default_cooldown_sec: int = 60
    repair_failure_cooldown_sec: int = 180
    memory_conflict_cooldown_sec: int = 120
    stale_memory_cooldown_sec: int = 300
    dream_cooldown_sec: int = 1800


@dataclass(frozen=True)
class LegacyPolicyConfig:
    enabled: bool = True
    allow_shared_maintenance: bool = False
    require_user_approval_for: tuple[LegacyGoalType, ...] = (
        LegacyGoalType.REQUEST_USER_CONFIRMATION,
        LegacyGoalType.REVIEW_REPAIR_FAILURE,
    )


@dataclass(frozen=True)
class LegacyPlannerConfig:
    default_priority: int = 50
    default_time_budget_sec: int = 45
    default_retry_budget: int = 1
    allow_user_message_proposals: bool = False
    default_tool_scope: tuple[str, ...] = ()


@dataclass(frozen=True)
class LegacyCommitConfig:
    min_candidate_confidence: float = 0.65
    reject_inferred_conflict_with_verified: bool = True


@dataclass(frozen=True)
class LegacyDreamConfig:
    enabled: bool = True
    min_staged_candidates: int = 1
    cooldown_sec: int = 0
    merge_confidence_floor: float = 0.7
    max_candidates_per_run: int = 25
    summary_window: int = 3
    summary_max_words: int = 72
    churn_attention_floor: int = 2
    conflict_summary_max_keys: int = 3


@dataclass(frozen=True)
class LegacySupervisorConfig:
    budgets: LegacyBudgetConfig = field(default_factory=LegacyBudgetConfig)
    cooldowns: LegacyCooldownConfig = field(default_factory=LegacyCooldownConfig)
    policy: LegacyPolicyConfig = field(default_factory=LegacyPolicyConfig)
    planner: LegacyPlannerConfig = field(default_factory=LegacyPlannerConfig)
    commit: LegacyCommitConfig = field(default_factory=LegacyCommitConfig)
    dream: LegacyDreamConfig = field(default_factory=LegacyDreamConfig)
