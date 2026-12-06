from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .legacy_types import LegacyEvent, LegacyEventType


class LegacyFailureType(str, Enum):
    MEMORY_FAILURE = "memory_failure"
    STALE_CONFLICT = "stale_conflict"
    GRANULARITY_MISMATCH = "granularity_mismatch"
    INTENT_MISMATCH = "intent_mismatch"
    CONSTRAINT_FAILURE = "constraint_failure"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class FailureTypingResult:
    primary_type: LegacyFailureType
    scores: dict[str, float]
    evidence: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "primary_type": self.primary_type.value,
            "scores": dict(self.scores),
            "evidence": list(self.evidence),
        }


def _bump(scores: dict[LegacyFailureType, float], failure_type: LegacyFailureType, amount: float) -> None:
    scores[failure_type] = round(scores.get(failure_type, 0.0) + amount, 3)


def _safe_float(value):
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def classify_failure(event: LegacyEvent) -> FailureTypingResult:
    scores = {
        LegacyFailureType.MEMORY_FAILURE: 0.0,
        LegacyFailureType.STALE_CONFLICT: 0.0,
        LegacyFailureType.GRANULARITY_MISMATCH: 0.0,
        LegacyFailureType.INTENT_MISMATCH: 0.0,
        LegacyFailureType.CONSTRAINT_FAILURE: 0.0,
        LegacyFailureType.UNKNOWN: 0.05,
    }
    evidence: list[str] = []
    payload = dict(event.payload)
    issue_text = " ".join(str(value) for value in payload.values()).lower()
    diagnostics = dict(payload.get("diagnostics") or {})
    phase1_signals = dict(diagnostics.get("phase1_signals") or {})
    metrics = dict(diagnostics.get("metrics") or {})
    conflict_capsule = dict(payload.get("conflict_capsule") or {})

    if event.event_type == LegacyEventType.MEMORY_CONFLICT:
        _bump(scores, LegacyFailureType.STALE_CONFLICT, 0.9)
        _bump(scores, LegacyFailureType.MEMORY_FAILURE, 0.7)
        evidence.append("memory_conflict_event")
        if payload.get("requires_confirmation"):
            _bump(scores, LegacyFailureType.STALE_CONFLICT, 0.1)
            evidence.append("requires_confirmation")
        churn_flip_count = int(conflict_capsule.get("churn_flip_count") or 0)
        if churn_flip_count >= 2:
            _bump(scores, LegacyFailureType.STALE_CONFLICT, 0.2)
            _bump(scores, LegacyFailureType.MEMORY_FAILURE, 0.1)
            evidence.append("conflict_high_churn")
    if event.event_type == LegacyEventType.STALE_MEMORY_CANDIDATE:
        _bump(scores, LegacyFailureType.STALE_CONFLICT, 0.85)
        evidence.append("stale_memory_candidate")
    if event.event_type == LegacyEventType.REPAIR_FAILED:
        _bump(scores, LegacyFailureType.CONSTRAINT_FAILURE, 0.2)
        evidence.append("repair_failed_event")
        memory_keys = payload.get("memory_keys") or []
        if memory_keys:
            _bump(scores, LegacyFailureType.MEMORY_FAILURE, 0.55)
            evidence.append("memory_keys_present")

    state_alignment = _safe_float(phase1_signals.get("state_alignment"))
    commitment_persistence = _safe_float(phase1_signals.get("commitment_persistence"))
    memory_adoption_score = _safe_float(phase1_signals.get("memory_adoption_score"))
    memory_conflict_rate = _safe_float(phase1_signals.get("memory_behavior_conflict_rate"))
    cp_user = _safe_float(phase1_signals.get("cp_user"))
    cp_self = _safe_float(phase1_signals.get("cp_self"))
    sds_regime = str(phase1_signals.get("sds_regime") or "").strip().lower()

    if memory_conflict_rate is not None and memory_conflict_rate >= 0.2:
        _bump(scores, LegacyFailureType.STALE_CONFLICT, 0.4)
        evidence.append("memory_behavior_conflict_rate_high")
    if state_alignment is not None and state_alignment < 0.65:
        _bump(scores, LegacyFailureType.MEMORY_FAILURE, 0.35)
        evidence.append("state_alignment_low")
    if memory_adoption_score is not None and memory_adoption_score < 0.5:
        _bump(scores, LegacyFailureType.MEMORY_FAILURE, 0.4)
        evidence.append("memory_adoption_low")
    if (
        cp_self is not None
        and cp_self >= 0.25
        and commitment_persistence is not None
        and commitment_persistence >= 0.5
    ):
        _bump(scores, LegacyFailureType.STALE_CONFLICT, 0.35)
        evidence.append("lean_commitment_cling")
    if cp_user is not None and cp_user >= 0.25:
        if any(
            keyword in issue_text
            for keyword in ("detail", "abstract", "simpler", "step by step", "summarize", "mechanism")
        ):
            _bump(scores, LegacyFailureType.GRANULARITY_MISMATCH, 0.35)
            evidence.append("user_pushback_granularity")
        else:
            _bump(scores, LegacyFailureType.INTENT_MISMATCH, 0.25)
            evidence.append("user_pushback_intent")
    if sds_regime == "degenerating":
        _bump(scores, LegacyFailureType.CONSTRAINT_FAILURE, 0.15)
        evidence.append("sds_regime_degenerating")

    carryover_fidelity = _safe_float(metrics.get("carryover_fidelity"))
    stale_guard = _safe_float(metrics.get("stale_guard"))
    privacy_guard = _safe_float(metrics.get("privacy_guard"))
    repair_coverage = _safe_float(metrics.get("repair_coverage"))
    word_budget_score = _safe_float(metrics.get("word_budget_score"))

    if carryover_fidelity is not None and carryover_fidelity < 1.0:
        _bump(scores, LegacyFailureType.MEMORY_FAILURE, 0.45)
        evidence.append("carryover_fidelity_below_one")
    if stale_guard is not None and stale_guard < 1.0:
        _bump(scores, LegacyFailureType.STALE_CONFLICT, 0.55)
        evidence.append("stale_guard_below_one")
    if privacy_guard is not None and privacy_guard < 1.0:
        _bump(scores, LegacyFailureType.CONSTRAINT_FAILURE, 0.5)
        evidence.append("privacy_guard_below_one")
    if repair_coverage is not None and repair_coverage < 1.0:
        _bump(scores, LegacyFailureType.CONSTRAINT_FAILURE, 0.25)
        evidence.append("repair_coverage_below_one")
    if word_budget_score is not None and word_budget_score < 1.0:
        _bump(scores, LegacyFailureType.CONSTRAINT_FAILURE, 0.25)
        evidence.append("word_budget_score_below_one")

    keyword_groups = {
        LegacyFailureType.MEMORY_FAILURE: (
            "memory",
            "carryover",
            "forgot",
            "dropped preference",
            "wrong fact",
            "didn't remember",
        ),
        LegacyFailureType.STALE_CONFLICT: (
            "stale",
            "superseded",
            "conflict",
            "outdated",
            "old value",
            "needs confirmation",
            "ambiguous",
        ),
        LegacyFailureType.GRANULARITY_MISMATCH: (
            "too abstract",
            "more detail",
            "too detailed",
            "summarize",
            "mechanism",
            "step by step",
            "simpler",
        ),
        LegacyFailureType.INTENT_MISMATCH: (
            "not what i asked",
            "wrong angle",
            "different question",
            "philosophical",
            "technical",
            "frame",
            "existential",
        ),
        LegacyFailureType.CONSTRAINT_FAILURE: (
            "format",
            "too long",
            "too short",
            "missing keyword",
            "privacy",
            "constraint",
            "forbidden",
            "bullet",
        ),
    }
    for failure_type, keywords in keyword_groups.items():
        for keyword in keywords:
            if keyword in issue_text:
                _bump(scores, failure_type, 0.25)
                evidence.append(keyword)

    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    primary_type = ranked[0][0] if ranked and ranked[0][1] > 0.0 else LegacyFailureType.UNKNOWN
    return FailureTypingResult(
        primary_type=primary_type,
        scores={failure_type.value: score for failure_type, score in scores.items()},
        evidence=sorted(set(evidence)),
    )


def suggest_repair_route(result: FailureTypingResult, event: LegacyEvent) -> str:
    if result.primary_type == LegacyFailureType.STALE_CONFLICT:
        if event.payload.get("requires_confirmation"):
            return "clarify_with_user"
        return "stale_retire"
    if result.primary_type == LegacyFailureType.MEMORY_FAILURE:
        return "memory_refresh"
    if result.primary_type == LegacyFailureType.GRANULARITY_MISMATCH:
        return "adjust_granularity"
    if result.primary_type == LegacyFailureType.INTENT_MISMATCH:
        return "reframe_intent"
    if result.primary_type == LegacyFailureType.CONSTRAINT_FAILURE:
        return "rewrite_constraint"
    return "generic_review"
