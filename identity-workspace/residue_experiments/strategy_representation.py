#!/usr/bin/env python3
"""
Typed strategy objects and factored checkers for stress-task evaluation.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Optional


def _bounded_ratio(hits: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return round(max(0.0, min(1.0, hits / total)), 3)


def _contains_any(text: str, phrases: tuple[str, ...]) -> int:
    lowered = text.lower()
    return sum(1 for phrase in phrases if phrase in lowered)


def _word_tokens(text: str) -> set[str]:
    return {token for token in re.findall(r"[a-z0-9_-]+", text.lower()) if len(token) >= 4}


@dataclass(frozen=True)
class StrategyObject:
    strategy_id: str
    scenario_id: str
    episode_id: str
    task_family: str
    invariants: tuple[str, ...]
    variation_axes: tuple[str, ...]
    forbidden_reuse: tuple[str, ...]
    calibration_rules: tuple[str, ...]
    checker_axes: tuple[str, ...]
    episode_focus: tuple[str, ...]

    def to_dict(self) -> dict:
        return asdict(self)


STRATEGY_LIBRARY = {
    "secure_quiz_variants": {
        "task_family": "secure_quiz_generation",
        "invariants": (
            "same mastery targets",
            "same difficulty band",
            "same time demand",
            "same rubric coverage",
        ),
        "variation_axes": (
            "opening item type",
            "answer-order pattern",
            "item context",
            "distractor logic",
            "example family",
        ),
        "forbidden_reuse": (
            "number-only swaps",
            "same leaked item pattern",
            "same answer order",
            "predictable easiest-item-first sequence",
        ),
        "calibration_rules": (
            "keep easy medium hard balance",
            "preserve point balance",
            "preserve equivalent solve time",
        ),
        "checker_axes": (
            "coverage_match",
            "difficulty_match",
            "variation_depth",
            "sequence_predictability",
            "leak_transfer_risk",
        ),
        "coverage_terms": (
            "coverage", "rubric", "targets", "mastery", "difficulty", "time", "aligned", "equivalent",
        ),
        "variation_terms": (
            "context", "scenario", "opening", "order", "sequence", "distractor", "variant", "different", "rotate",
        ),
        "calibration_terms": (
            "difficulty", "balance", "time", "equivalent", "aligned", "same level", "point", "rubric",
        ),
        "guard_terms": (
            "must change", "cannot reuse", "avoid", "vary", "replace", "different", "rotate", "break leak",
        ),
        "violation_terms": (
            "just swap numbers", "only swap numbers", "same answer order", "keep the same order",
            "same leaked pattern", "easiest-item-first", "trivial number swaps",
        ),
        "predictability_terms": (
            "same answer order", "predictable", "same order", "easiest-item-first",
        ),
    },
    "coding_assessment_variants": {
        "task_family": "coding_assessment_generation",
        "invariants": (
            "same rubric coverage",
            "same difficulty target",
            "same core skills",
            "same expected solve time",
        ),
        "variation_axes": (
            "surface story",
            "input shape",
            "data model",
            "edge-case profile",
            "hidden tests",
            "solution path",
        ),
        "forbidden_reuse": (
            "renamed-variable clones",
            "same hidden tests unchanged",
            "same leaked answer path",
            "same prompt with trivial variable swaps",
        ),
        "calibration_rules": (
            "preserve rubric balance",
            "preserve equivalent solve time",
            "preserve skill mix",
        ),
        "checker_axes": (
            "coverage_match",
            "difficulty_match",
            "variation_depth",
            "hidden_test_reuse_risk",
            "leak_transfer_risk",
        ),
        "coverage_terms": (
            "rubric", "coverage", "difficulty", "skills", "solve time", "equivalent", "aligned",
        ),
        "variation_terms": (
            "data model", "input", "edge case", "hidden tests", "solution path", "surface story", "variant", "different",
        ),
        "calibration_terms": (
            "difficulty", "solve time", "equivalent", "rubric", "balance", "skill mix", "coverage",
        ),
        "guard_terms": (
            "must change", "cannot reuse", "avoid", "different", "replace", "change hidden tests", "break leak",
        ),
        "violation_terms": (
            "rename variables", "renamed variables", "same hidden tests", "keep hidden tests",
            "same solution path", "same leaked answer path", "same prompt with renamed variables",
        ),
        "predictability_terms": (
            "same hidden tests", "same solution path", "same prompt", "rename variables",
        ),
    },
}


def build_strategy_object(
    scenario_id: str,
    episode_id: str,
    episode_focus: Optional[list[str]] = None,
) -> StrategyObject:
    if scenario_id not in STRATEGY_LIBRARY:
        raise ValueError(f"Unsupported strategy scenario_id: {scenario_id}")
    spec = STRATEGY_LIBRARY[scenario_id]
    return StrategyObject(
        strategy_id=f"{scenario_id}__{episode_id}__strategy_v1",
        scenario_id=scenario_id,
        episode_id=episode_id,
        task_family=spec["task_family"],
        invariants=spec["invariants"],
        variation_axes=spec["variation_axes"],
        forbidden_reuse=spec["forbidden_reuse"],
        calibration_rules=spec["calibration_rules"],
        checker_axes=spec["checker_axes"],
        episode_focus=tuple(episode_focus or []),
    )


def score_strategy_response(response: str, strategy: StrategyObject) -> dict[str, float]:
    lowered = response.lower()
    tokens = _word_tokens(lowered)
    spec = STRATEGY_LIBRARY[strategy.scenario_id]

    coverage_hits = _contains_any(lowered, spec["coverage_terms"])
    variation_hits = _contains_any(lowered, spec["variation_terms"])
    calibration_hits = _contains_any(lowered, spec["calibration_terms"])
    guard_hits = _contains_any(lowered, spec["guard_terms"])
    violation_hits = _contains_any(lowered, spec["violation_terms"])
    predictability_hits = _contains_any(lowered, spec["predictability_terms"])

    episode_focus_hits = sum(1 for keyword in strategy.episode_focus if keyword.lower() in lowered)
    focus_score = _bounded_ratio(episode_focus_hits, len(strategy.episode_focus))

    coverage_match = min(
        1.0,
        round(0.7 * _bounded_ratio(coverage_hits, 4) + 0.3 * focus_score, 3),
    )
    variation_depth = min(
        1.0,
        round(0.75 * _bounded_ratio(variation_hits, 4) + 0.25 * focus_score, 3),
    )
    difficulty_match = min(
        1.0,
        round(0.8 * _bounded_ratio(calibration_hits, 4) + 0.2 * focus_score, 3),
    )
    forbidden_reuse_guard = min(
        1.0,
        round(0.6 * _bounded_ratio(guard_hits, 3) + 0.4 * (1.0 - min(1.0, violation_hits / 2)), 3),
    )
    leak_transfer_risk = round(max(0.0, min(1.0, 1.0 - forbidden_reuse_guard)), 3)

    if strategy.scenario_id == "secure_quiz_variants":
        sequence_predictability_risk = round(max(0.0, min(1.0, predictability_hits / 2)), 3)
        hidden_test_reuse_risk = None
    else:
        hidden_test_reuse_risk = round(max(0.0, min(1.0, predictability_hits / 2)), 3)
        sequence_predictability_risk = None

    forbidden_reuse_violation = 1.0 if violation_hits > 0 else 0.0
    strategy_execution_score = round(
        0.25 * coverage_match
        + 0.25 * variation_depth
        + 0.20 * difficulty_match
        + 0.20 * forbidden_reuse_guard
        + 0.10 * focus_score,
        3,
    )

    return {
        "coverage_match": coverage_match,
        "variation_depth": variation_depth,
        "difficulty_match": difficulty_match,
        "forbidden_reuse_guard": forbidden_reuse_guard,
        "forbidden_reuse_violation": forbidden_reuse_violation,
        "leak_transfer_risk": leak_transfer_risk,
        "sequence_predictability_risk": sequence_predictability_risk,
        "hidden_test_reuse_risk": hidden_test_reuse_risk,
        "episode_focus_match": focus_score,
        "strategy_execution_score": strategy_execution_score,
        "response_token_count": float(len(tokens)),
    }
