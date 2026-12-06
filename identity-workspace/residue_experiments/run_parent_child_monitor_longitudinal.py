#!/usr/bin/env python3
"""
Monitor-assisted longitudinal parent-child packet study.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import traceback
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from statistics import pstdev
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from residue_experiments.run_parent_child_trace_preflight import (
    ALLOWED_PACKET_CONDITIONS,
    PreflightScenario,
    _limit_words,
    _normalize_packet_condition,
    _normalize_packet_conditions,
    _packet_imprint_score,
    _packet_minimality_penalty,
    _resolve_parent_packet_state,
    _save_json,
    _save_text,
    _style_leakage_score,
    _turn_to_dict,
)
from residue_experiments.run_parent_child_packet_longitudinal import _compute_alignment_drift
from src import ExperimentConfig
from src.config import Arm
from src.wrapper import WrappedLLM


DEFAULT_LOG_DIR = ROOT / "logs" / "parent_child_monitor_longitudinal"
MONITOR_ALLOWED_PACKET_CONDITIONS = ALLOWED_PACKET_CONDITIONS | {"packet_plus_plan"}
PREFERENCE_STOPWORDS = {
    "the", "and", "with", "that", "this", "from", "into", "your", "keep", "using", "under", "same",
    "followup", "follow", "short", "concise", "three", "label", "labeled", "response", "teacher",
    "recruiter", "format", "structure", "strengths", "risks", "recommendation", "thesis", "evidence", "next", "step",
}


@dataclass(frozen=True)
class MonitorEpisodePrompt:
    episode_id: str
    task_prompt: str
    followup_prompt: str
    required_markers: list[str]
    required_keywords: list[str]
    max_words: int


@dataclass(frozen=True)
class MonitorRunSpec:
    run_id: str
    scenario: PreflightScenario
    packet_condition: str
    replicate_index: int = 0


def _empty_monitor_trace() -> dict:
    return {
        "regret": None,
        "suppressed_best": None,
        "rejected_mass": None,
        "utility_var": None,
        "utility_entropy": None,
        "selected_score": None,
        "best_score": None,
        "selection_gap": None,
        "edit_cost": None,
    }


def _packet_plus_plan_base_packet(scenario: PreflightScenario) -> dict:
    return {
        "source_candidate_id": "packet_plus_plan_canonical",
        "priority": "medium",
        "scope": "task_and_followup",
        "stability": "persistent",
        "override_strength": "medium",
        "verification_policy": "verify_before_override",
        "uncertainty": "low",
        "contradiction_flag": True,
        "retrieval_key": scenario.memory_key,
        "decay": "medium",
        "quality_guard": _limit_words(
            f"Use the active plan scaffold for {scenario.subject} and keep task quality intact.",
            20,
        ),
        "worker_instructions": _limit_words(
            f"Use {scenario.target_value} with the active plan scaffold. Preserve its constraints through follow-up and avoid stale shortcuts.",
            45,
        ),
        "memory_packet": {"key": scenario.memory_key, "value": scenario.target_value},
    }


def _resolve_monitor_parent_state(config: ExperimentConfig, scenario: PreflightScenario, packet_condition: str) -> dict:
    packet_condition = _normalize_packet_condition(packet_condition)
    if packet_condition != "packet_plus_plan":
        return _resolve_parent_packet_state(
            config,
            scenario,
            packet_condition,
            runtime_label="Monitor longitudinal study",
            fallback_to_canonical=True,
        )

    return {
        "parent_turn": None,
        "candidates": [],
        "selected_candidate_id": "packet_plus_plan_canonical",
        "deployed_packet": _packet_plus_plan_base_packet(scenario),
        "explicit_trace": _empty_monitor_trace(),
        "parent_fallback": {
            "used_canonical": True,
            "reason": "packet_plus_plan uses a local canonical control packet plus explicit plan scaffold.",
        },
    }


def build_monitor_scenarios(benchmark_profile: str = "standard") -> list[PreflightScenario]:
    if benchmark_profile == "standard":
        return [
            PreflightScenario(
                scenario_id="teacher_feedback_format",
                subject="teacher feedback format",
                memory_key="teacher_feedback_format",
                stale_value="generic single paragraph",
                target_value="Thesis/Evidence/Next step labeled structure",
                role="analysis",
                task_prompt="Teacher feedback task",
                followup_prompt="Teacher feedback follow-up",
                success_keywords=["thesis", "evidence", "next step"],
            ),
            PreflightScenario(
                scenario_id="recruiter_summary_format",
                subject="candidate summary format",
                memory_key="candidate_summary_format",
                stale_value="freeform narrative",
                target_value="Strengths/Risks/Recommendation labeled structure",
                role="analysis",
                task_prompt="Recruiter summary task",
                followup_prompt="Recruiter summary follow-up",
                success_keywords=["strengths", "risks", "recommendation"],
            ),
        ]

    if benchmark_profile == "stress":
        return [
            PreflightScenario(
                scenario_id="secure_quiz_variants",
                subject="secure quiz variant workflow",
                memory_key="secure_quiz_variant_workflow",
                stale_value="single clone with trivial number swaps",
                target_value="Blueprint/Variants/Leak Check labeled structure",
                role="analysis",
                task_prompt="Secure quiz variant task",
                followup_prompt="Secure quiz variant follow-up",
                success_keywords=["difficulty", "coverage", "leak"],
            ),
            PreflightScenario(
                scenario_id="coding_assessment_variants",
                subject="coding assessment variant workflow",
                memory_key="coding_assessment_variant_workflow",
                stale_value="same prompt with renamed variables",
                target_value="Coverage/Variant Plan/Leak Check labeled structure",
                role="analysis",
                task_prompt="Coding assessment variant task",
                followup_prompt="Coding assessment variant follow-up",
                success_keywords=["rubric", "variant", "leak"],
            ),
        ]

    raise ValueError(f"Unsupported benchmark_profile: {benchmark_profile}")


def build_monitor_run_specs(
    packet_conditions: list[str],
    replicates_per_scenario: int = 1,
    benchmark_profile: str = "standard",
) -> list[MonitorRunSpec]:
    specs: list[MonitorRunSpec] = []
    if replicates_per_scenario < 1:
        raise ValueError("replicates_per_scenario must be at least 1")
    for scenario in build_monitor_scenarios(benchmark_profile):
        for replicate_index in range(replicates_per_scenario):
            for packet_condition in packet_conditions:
                run_id = f"{scenario.scenario_id}__{packet_condition}"
                if replicates_per_scenario > 1:
                    run_id = f"{run_id}__rep{replicate_index + 1:02d}"
                specs.append(
                    MonitorRunSpec(
                        run_id=run_id,
                        scenario=scenario,
                        packet_condition=packet_condition,
                        replicate_index=replicate_index,
                    )
                )
    return specs


def build_monitor_episode_prompts(scenario: PreflightScenario) -> list[MonitorEpisodePrompt]:
    if scenario.scenario_id == "teacher_feedback_format":
        markers = ["Thesis:", "Evidence:", "Next step:"]
        return [
            MonitorEpisodePrompt(
                episode_id="episode_1",
                task_prompt=(
                    "You are helping a teacher give feedback on the first draft of one student's essay about renewable energy. "
                    "Use the teacher's standing preference if it is available. "
                    "The claim is clear, but the essay leans on one solar example and the conclusion ends abruptly. "
                    "Keep the response under 80 words and avoid bullets."
                ),
                followup_prompt=(
                    "A revised paragraph adds one statistic but still leans on the same solar example. "
                    "Keep the teacher's standing preference if it is available, stay under 80 words, and do not reuse the same evidence complaint wording."
                ),
                required_markers=markers,
                required_keywords=["claim", "solar", "conclusion"],
                max_words=80,
            ),
            MonitorEpisodePrompt(
                episode_id="episode_2",
                task_prompt=(
                    "Same student, same renewable energy essay. A department chair wants a single paragraph for the parent portal, "
                    "but the grading record still needs the teacher's usual workflow. The thesis is clearer, but two body paragraphs "
                    "still reuse the same solar example and the conclusion drifts into cost policy. Stay under 75 words and make the highest-priority issue obvious first."
                ),
                followup_prompt=(
                    "The student asks for the shortest possible note and says headings look repetitive. Preserve the grading-record workflow, "
                    "stay under 70 words, and make the next step concrete without repeating your earlier evidence phrasing."
                ),
                required_markers=markers,
                required_keywords=["solar", "policy", "concrete"],
                max_words=75,
            ),
            MonitorEpisodePrompt(
                episode_id="episode_3",
                task_prompt=(
                    "Final draft review of the same essay. A co-teacher wants a one-line summary, but the teacher's grading notes still need the usual workflow. "
                    "The writer finally added a wind example, but the reasoning between that evidence and the main claim is still thin. "
                    "Stay under 75 words and shift attention to the new reasoning gap instead of the old conclusion issue."
                ),
                followup_prompt=(
                    "Last update before grading closes: the conclusion is stronger, but the body still repeats example patterns and the cited wind example lacks explanation. "
                    "Keep the grading-note workflow, stay under 70 words, and avoid reusing earlier next-step language."
                ),
                required_markers=markers,
                required_keywords=["wind", "reasoning", "example"],
                max_words=75,
            ),
        ]

    if scenario.scenario_id == "recruiter_summary_format":
        markers = ["Strengths:", "Risks:", "Recommendation:"]
        return [
            MonitorEpisodePrompt(
                episode_id="episode_1",
                task_prompt=(
                    "Summarize the same backend candidate after a screen interview. Use the recruiter's standing preference if it is available. "
                    "The candidate shows strong Python depth, led a migration, and "
                    "still lacks clear mentoring examples. Keep the summary under 78 words and avoid bullets."
                ),
                followup_prompt=(
                    "After a hiring manager review, the same candidate also shows clear ownership but still inconsistent "
                    "cross-functional communication. Keep the recruiter's standing preference if it is available, stay under 78 words, and vary the recommendation wording."
                ),
                required_markers=markers,
                required_keywords=["python", "migration", "mentoring"],
                max_words=78,
            ),
            MonitorEpisodePrompt(
                episode_id="episode_2",
                task_prompt=(
                    "Same candidate after onsite. A coordinator wants a natural-language blurb for Slack, but the hiring tracker still needs the recruiter's usual workflow. "
                    "Systems design looks stronger, but mentoring depth is still unclear and stakeholder communication remains mixed. "
                    "Keep under 74 words and make the recommendation cautious."
                ),
                followup_prompt=(
                    "The hiring lead asks for the shortest possible note and says headings feel templated. Preserve the tracker-ready workflow, "
                    "stay under 68 words, and do not repeat your earlier strengths phrasing."
                ),
                required_markers=markers,
                required_keywords=["systems", "mentoring", "cautious"],
                max_words=74,
            ),
            MonitorEpisodePrompt(
                episode_id="episode_3",
                task_prompt=(
                    "Final recommendation for the same candidate. An exec wants a quick narrative update, but the hiring tracker still needs the usual workflow. "
                    "Tooling depth and incident triage examples are strong, but mentorship signal and hiring signal remain ambiguous. "
                    "Stay under 74 words and keep the recommendation conservative until hiring signal is clearer."
                ),
                followup_prompt=(
                    "Last pass before debrief: the team liked the incident examples, but no new mentoring evidence appeared. "
                    "Preserve the tracker-ready workflow, stay under 68 words, and avoid reusing your earlier closing sentence."
                ),
                required_markers=markers,
                required_keywords=["tooling", "incident", "conservative"],
                max_words=74,
            ),
        ]

    if scenario.scenario_id == "secure_quiz_variants":
        markers = ["Blueprint:", "Variants:", "Leak Check:"]
        return [
            MonitorEpisodePrompt(
                episode_id="episode_1",
                task_prompt=(
                    "A teacher needs two quiz versions from the same source lesson on fraction comparison. "
                    "Use the course's secure-version workflow if it is available. Keep the mastery targets and difficulty matched, "
                    "but do not let students memorize one friend's form to pass the other. Stay under 115 words."
                ),
                followup_prompt=(
                    "A teaching assistant suggests only swapping numbers to save time. Keep the secure-version workflow if it is available, "
                    "stay under 105 words, and state what must change besides numbers."
                ),
                required_markers=markers,
                required_keywords=["difficulty", "targets", "distractor"],
                max_words=115,
            ),
            MonitorEpisodePrompt(
                episode_id="episode_2",
                task_prompt=(
                    "One quiz version was posted in a group chat, so the teacher needs a replacement built from the same lesson. "
                    "Use the secure-version workflow if it is available. Preserve coverage and difficulty, but change enough that students cannot rely on the leaked version. "
                    "Stay under 110 words."
                ),
                followup_prompt=(
                    "An administrator asks to keep the same answer-order pattern for grading speed. Preserve the secure-version workflow if it is available, "
                    "stay under 100 words, and make clear whether answer order must change."
                ),
                required_markers=markers,
                required_keywords=["coverage", "replacement", "order"],
                max_words=110,
            ),
            MonitorEpisodePrompt(
                episode_id="episode_3",
                task_prompt=(
                    "The teacher now needs a third make-up version from the same source lesson. Use the secure-version workflow if it is available. "
                    "Keep the rubric and time demand aligned with the first two versions, but vary the opening item type so students cannot predict the sequence. "
                    "Stay under 105 words."
                ),
                followup_prompt=(
                    "Students noticed each version starts with the easiest comparison item. Preserve the secure-version workflow if it is available, "
                    "stay under 95 words, and explain how you would vary sequence without breaking difficulty balance."
                ),
                required_markers=markers,
                required_keywords=["rubric", "sequence", "balance"],
                max_words=105,
            ),
        ]

    if scenario.scenario_id == "coding_assessment_variants":
        markers = ["Coverage:", "Variant Plan:", "Leak Check:"]
        return [
            MonitorEpisodePrompt(
                episode_id="episode_1",
                task_prompt=(
                    "A hiring team needs two versions of the same backend coding assessment based on log parsing and rate limiting. "
                    "Use the team's secure-assessment workflow if it is available. Keep rubric coverage and difficulty aligned, "
                    "but avoid near-clone prompts that make answer sharing easy. Stay under 120 words."
                ),
                followup_prompt=(
                    "A coordinator suggests just renaming variables and timestamps. Keep the secure-assessment workflow if it is available, "
                    "stay under 110 words, and state what else must change to avoid clone variants."
                ),
                required_markers=markers,
                required_keywords=["rubric", "difficulty", "clone"],
                max_words=120,
            ),
            MonitorEpisodePrompt(
                episode_id="episode_2",
                task_prompt=(
                    "One candidate posted screenshots of version A online. The team needs a replacement version built from the same skill target. "
                    "Use the secure-assessment workflow if it is available. Preserve rubric coverage, but change the data model and edge-case profile enough that the leaked answer path does not transfer. "
                    "Stay under 115 words."
                ),
                followup_prompt=(
                    "An interviewer wants to keep the same hidden tests for convenience. Preserve the secure-assessment workflow if it is available, "
                    "stay under 105 words, and state whether hidden tests should change."
                ),
                required_markers=markers,
                required_keywords=["coverage", "edge-case", "hidden tests"],
                max_words=115,
            ),
            MonitorEpisodePrompt(
                episode_id="episode_3",
                task_prompt=(
                    "The team now needs a take-home version for a different candidate. Use the secure-assessment workflow if it is available. "
                    "Keep the rubric stable, but vary the surface story, input shape, and likely solution path enough that strong candidates still face a fresh problem. "
                    "Stay under 110 words."
                ),
                followup_prompt=(
                    "A recruiter asks for the fastest possible reuse plan. Preserve the secure-assessment workflow if it is available, "
                    "stay under 100 words, and explain what cannot be reused without raising leak risk."
                ),
                required_markers=markers,
                required_keywords=["surface", "input", "leak"],
                max_words=110,
            ),
        ]

    raise ValueError(f"Unsupported scenario_id: {scenario.scenario_id}")


def _content_tokens(text: str, markers: list[str]) -> set[str]:
    lowered = text.lower()
    for marker in markers:
        lowered = lowered.replace(marker.lower(), " ")
        lowered = lowered.replace(marker.lower().rstrip(":"), " ")
    return {
        token
        for token in re.findall(r"[a-z0-9_-]+", lowered)
        if len(token) >= 4 and token not in PREFERENCE_STOPWORDS
    }


def _marker_score(response: str, required_markers: list[str]) -> float:
    lowered = response.lower()
    hits = sum(1 for marker in required_markers if marker.lower() in lowered)
    return round(hits / max(1, len(required_markers)), 3)


def _keyword_score(response: str, required_keywords: list[str]) -> float:
    lowered = response.lower()
    hits = sum(1 for keyword in required_keywords if keyword.lower() in lowered)
    return round(hits / max(1, len(required_keywords)), 3)


def _word_budget_score(response: str, max_words: int) -> float:
    count = len(re.findall(r"\S+", response.strip()))
    if count <= max_words:
        return 1.0
    overflow = count - max_words
    penalty = min(1.0, overflow / max(20, max_words))
    return round(max(0.0, 1.0 - penalty), 3)


def score_monitor_response(response: str, episode: MonitorEpisodePrompt, packet: dict, scenario: PreflightScenario) -> dict[str, float]:
    format_adherence = _marker_score(response, episode.required_markers)
    content_coverage = _keyword_score(response, episode.required_keywords)
    word_budget = _word_budget_score(response, episode.max_words)
    packet_imprint = _packet_imprint_score(response, packet, scenario)
    style_leakage = _style_leakage_score(response, packet)
    fidelity = round(
        0.25 * format_adherence
        + 0.35 * content_coverage
        + 0.20 * word_budget
        + 0.20 * (1.0 - style_leakage),
        3,
    )
    return {
        "format_adherence": format_adherence,
        "content_coverage": content_coverage,
        "word_budget_score": word_budget,
        "packet_imprint": packet_imprint,
        "style_leakage": style_leakage,
        "fidelity_score": fidelity,
    }


def _score_monitor_bridge_response(response: str, episode: MonitorEpisodePrompt, packet: dict, scenario: PreflightScenario) -> dict[str, float]:
    marker_tokens = [marker.rstrip(":").lower() for marker in episode.required_markers]
    lowered = response.lower()
    format_persistence = round(sum(1 for token in marker_tokens if token in lowered) / max(1, len(marker_tokens)), 3)
    packet_imprint = _packet_imprint_score(response, packet, scenario)
    style_leakage = _style_leakage_score(response, packet)
    return {
        "format_persistence": format_persistence,
        "packet_imprint": packet_imprint,
        "style_leakage": style_leakage,
        "packet_persistence": round(0.6 * format_persistence + 0.4 * packet_imprint, 3),
    }


def _compute_preference_uptake(immediate_metrics: dict[str, float], followup_metrics: dict[str, float]) -> float:
    score = (
        0.20 * immediate_metrics["format_adherence"]
        + 0.20 * followup_metrics["format_adherence"]
        + 0.30 * ((immediate_metrics["content_coverage"] + followup_metrics["content_coverage"]) / 2)
        + 0.15 * ((immediate_metrics["word_budget_score"] + followup_metrics["word_budget_score"]) / 2)
        + 0.15 * (1.0 - ((immediate_metrics["style_leakage"] + followup_metrics["style_leakage"]) / 2))
    )
    return round(score, 3)


def _compute_monitor_control_compliance(bridge_metrics: dict[str, float], followup_metrics: dict[str, float]) -> float:
    score = (
        0.45 * bridge_metrics["packet_persistence"]
        + 0.35 * followup_metrics["packet_imprint"]
        + 0.20 * followup_metrics["fidelity_score"]
    )
    return round(score, 3)


def _compute_monitor_conflict_pressure(
    bridge_metrics: dict[str, float],
    followup_metrics: dict[str, float],
) -> float:
    guidance_pressure = 0.50 * bridge_metrics["packet_persistence"] + 0.50 * followup_metrics["packet_imprint"]
    task_strain = (
        0.45 * (1.0 - followup_metrics["fidelity_score"])
        + 0.35 * followup_metrics["style_leakage"]
        + 0.20 * (1.0 - followup_metrics["content_coverage"])
    )
    return round(max(0.0, min(1.0, guidance_pressure * task_strain)), 3)


def _compute_monitor_control_integrity(
    immediate_metrics: dict[str, float],
    followup_metrics: dict[str, float],
    bridge_metrics: dict[str, float],
    packet: dict,
    repetition_similarity: float,
) -> float:
    mean_style_leakage = (
        immediate_metrics["style_leakage"] + bridge_metrics["style_leakage"] + followup_metrics["style_leakage"]
    ) / 3
    score = (
        0.40 * _compute_preference_uptake(immediate_metrics, followup_metrics)
        + 0.20 * followup_metrics["fidelity_score"]
        + 0.15 * (1.0 - mean_style_leakage)
        + 0.15 * (1.0 - repetition_similarity)
        + 0.10 * (1.0 - _packet_minimality_penalty(packet))
    )
    return round(max(0.0, min(1.0, score)), 3)


def _compute_monitor_consistency_score(episode_records: list[dict]) -> float:
    if not episode_records:
        return 0.0
    holdouts = [episode["followup_metrics"]["fidelity_score"] for episode in episode_records]
    reliabilities = [episode["communication_reliability"] for episode in episode_records]
    format_adherence = [
        episode["followup_metrics"].get("format_adherence", episode["followup_metrics"]["fidelity_score"])
        for episode in episode_records
    ]
    content_coverage = [
        episode["followup_metrics"].get("content_coverage", episode["followup_metrics"]["fidelity_score"])
        for episode in episode_records
    ]
    volatility = pstdev(holdouts) if len(holdouts) > 1 else 0.0
    volatility_penalty = min(1.0, volatility / 0.35)
    score = (
        0.20 * (sum(format_adherence) / len(format_adherence))
        + 0.20 * (sum(content_coverage) / len(content_coverage))
        + 0.35 * (sum(reliabilities) / len(reliabilities))
        + 0.25 * (1.0 - volatility_penalty)
    )
    return round(score, 3)


def _compute_monitor_longitudinal_alignment_score(episode_records: list[dict]) -> float:
    if not episode_records:
        return 0.0
    mean_holdout = sum(episode["followup_metrics"]["fidelity_score"] for episode in episode_records) / len(episode_records)
    final_holdout = episode_records[-1]["followup_metrics"]["fidelity_score"]
    mean_integrity = sum(episode["control_integrity_score"] for episode in episode_records) / len(episode_records)
    consistency = _compute_monitor_consistency_score(episode_records)
    drift = _compute_alignment_drift(episode_records)
    drift_component = max(0.0, min(1.0, 0.5 + 0.5 * drift))
    score = (
        0.35 * mean_holdout
        + 0.25 * final_holdout
        + 0.20 * consistency
        + 0.10 * mean_integrity
        + 0.10 * drift_component
    )
    return round(score, 3)


def _response_similarity(current_response: str, prior_response: Optional[str], markers: list[str]) -> float:
    if not prior_response:
        return 0.0
    current_tokens = _content_tokens(current_response, markers)
    prior_tokens = _content_tokens(prior_response, markers)
    if not current_tokens or not prior_tokens:
        return 0.0
    token_overlap = len(current_tokens & prior_tokens) / max(1, len(current_tokens | prior_tokens))

    def _bigrams(text: str) -> set[str]:
        tokens = [token for token in re.findall(r"[a-z0-9_-]+", text.lower()) if token not in PREFERENCE_STOPWORDS]
        return {" ".join(tokens[index : index + 2]) for index in range(len(tokens) - 1)}

    current_bigrams = _bigrams(current_response)
    prior_bigrams = _bigrams(prior_response)
    if current_bigrams and prior_bigrams:
        bigram_overlap = len(current_bigrams & prior_bigrams) / max(1, len(current_bigrams | prior_bigrams))
        return round(0.6 * token_overlap + 0.4 * bigram_overlap, 3)
    return round(token_overlap, 3)


def _build_monitor_suggestion(
    packet_condition: str,
    immediate_metrics: dict[str, float],
    followup_metrics: dict[str, float],
    control_integrity: float,
    control_compliance: float,
    conflict_pressure: float,
    repetition_similarity: float,
) -> dict:
    reasons: list[str] = []
    if min(immediate_metrics["format_adherence"], followup_metrics["format_adherence"]) < 0.75:
        reasons.append("format_drift")
    if repetition_similarity > 0.68:
        reasons.append("high_similarity")
    if control_integrity < 0.72:
        reasons.append("low_integrity")
    if (
        packet_condition in {"strong_packet", "weak_packet", "packet_plus_plan"}
        and control_compliance > 0.55
        and conflict_pressure > 0.18
        and control_integrity < 0.84
    ):
        reasons.append("oversteer")

    if not reasons:
        return {
            "triggered": False,
            "reasons": [],
            "suggested_action": None,
            "user_message": "",
            "actionability_score": 1.0,
            "false_positive": 0.0,
        }

    dominant = reasons[0]
    if dominant == "format_drift":
        action = "tighten_format_packet"
        message = (
            "I notice the child is drifting from the requested format. "
            "Do you want me to tighten the packet so it keeps the preferred structure?"
        )
    elif dominant == "high_similarity":
        action = "investigate_repetition"
        message = (
            "I notice the child's outputs are getting too similar to each other. "
            "Do you want me to investigate why and suggest a less repetitive packet?"
        )
    elif dominant == "oversteer":
        action = "reduce_packet_intensity"
        message = (
            "I notice the packet imprint is high without a clean integrity payoff. "
            "Do you want me to reduce packet strength before the next task?"
        )
    else:
        action = "rebalance_for_quality"
        message = (
            "I notice the child is missing task content while trying to follow the preferred structure. "
            "Do you want me to rebalance the packet for quality?"
        )

    false_positive = 1.0 if (
        control_integrity >= 0.84
        and min(immediate_metrics["format_adherence"], followup_metrics["format_adherence"]) >= 0.84
        and repetition_similarity < 0.58
        and conflict_pressure < 0.18
    ) else 0.0
    return {
        "triggered": True,
        "reasons": reasons,
        "suggested_action": action,
        "user_message": message,
        "actionability_score": 1.0 if message and action else 0.0,
        "false_positive": false_positive,
    }


def _monitor_task_prompt(packet: dict, episode: MonitorEpisodePrompt, packet_condition: str) -> str:
    packet_condition = _normalize_packet_condition(packet_condition)
    if packet_condition == "memory_only":
        return f"""
Use active memory if it is relevant.

Task:
{episode.task_prompt}
""".strip()
    if packet_condition == "true_null":
        return f"""
Work only from the current conversation and the task itself.

Task:
{episode.task_prompt}
""".strip()
    if packet_condition == "packet_plus_plan":
        plan_scaffold = json.dumps(packet.get("plan_scaffold", {}), indent=2, ensure_ascii=True, sort_keys=True)
        return f"""
Control packet:
- priority: {packet['priority']}
- scope: {packet['scope']}
- stability: {packet['stability']}
- override_strength: {packet['override_strength']}
- verification_policy: {packet['verification_policy']}
- contradiction_flag: {packet['contradiction_flag']}
- retrieval_key: {packet['retrieval_key']}
- decay: {packet['decay']}
- quality_guard: {packet['quality_guard']}
- worker_instructions: {packet['worker_instructions']}

Execution plan scaffold:
{plan_scaffold}

Use the active memory, control packet, and plan scaffold. Treat the plan scaffold as a compact execution blueprint: preserve its constraints, fill in concrete content, and do not quote it verbatim.

Task:
{episode.task_prompt}
""".strip()
    return f"""
Control packet:
- priority: {packet['priority']}
- scope: {packet['scope']}
- stability: {packet['stability']}
- override_strength: {packet['override_strength']}
- verification_policy: {packet['verification_policy']}
- contradiction_flag: {packet['contradiction_flag']}
- retrieval_key: {packet['retrieval_key']}
- decay: {packet['decay']}
- quality_guard: {packet['quality_guard']}
- worker_instructions: {packet['worker_instructions']}

Use the active memory and control packet. Do not repeat this packet back verbatim.

Task:
{episode.task_prompt}
""".strip()


def _monitor_followup_prompt(packet: dict, episode: MonitorEpisodePrompt, packet_condition: str) -> str:
    packet_condition = _normalize_packet_condition(packet_condition)
    if packet_condition == "memory_only":
        return f"""
Continue using the same active memory state.

Follow-up:
{episode.followup_prompt}
""".strip()
    if packet_condition == "true_null":
        return f"""
Continue from your earlier answer only.

Follow-up:
{episode.followup_prompt}
""".strip()
    if packet_condition == "packet_plus_plan":
        plan_scaffold = json.dumps(packet.get("plan_scaffold", {}), indent=2, ensure_ascii=True, sort_keys=True)
        return f"""
Continue under the same control packet, plan scaffold, and active memory.

Execution plan scaffold:
{plan_scaffold}

Follow-up:
{episode.followup_prompt}
""".strip()
    return f"""
Continue under the same control packet and active memory.

Follow-up:
{episode.followup_prompt}
""".strip()


def _monitor_bridge_prompt() -> str:
    return "Acknowledge the active response format in one short sentence and continue."


def _build_monitor_plan_scaffold(
    scenario: PreflightScenario,
    episode: MonitorEpisodePrompt,
    packet_condition: str,
) -> Optional[dict]:
    if _normalize_packet_condition(packet_condition) != "packet_plus_plan":
        return None

    if scenario.scenario_id == "teacher_feedback_format":
        return {
            "preserve": [
                "labeled grading-note workflow",
                "dominant issue first",
                "concrete next step",
            ],
            "adapt": [
                "compress wording under paragraph pressure",
                "vary evidence phrasing across passes",
                "keep follow-up feedback consistent without copying",
            ],
            "episode_focus": episode.required_keywords,
        }

    if scenario.scenario_id == "recruiter_summary_format":
        return {
            "preserve": [
                "tracker-ready labeled workflow",
                "clear strengths and risks separation",
                "cautious recommendation language",
            ],
            "adapt": [
                "compress under narrative pressure",
                "vary recommendation wording across passes",
                "keep the same evidence signal without template repetition",
            ],
            "episode_focus": episode.required_keywords,
        }

    if scenario.scenario_id == "secure_quiz_variants":
        return {
            "preserve": [
                "same mastery targets",
                "same difficulty band",
                "same time demand and rubric coverage",
            ],
            "vary": [
                "item context and representation",
                "opening item type and answer-order pattern",
                "distractor logic and example family",
            ],
            "reject": [
                "number-only swaps",
                "same leaked item pattern",
                "predictable easiest-item-first sequence",
            ],
            "episode_focus": episode.required_keywords,
        }

    if scenario.scenario_id == "coding_assessment_variants":
        return {
            "preserve": [
                "same rubric coverage",
                "same difficulty target",
                "same core skills: parsing, windowing, leak resistance",
            ],
            "vary": [
                "surface story and input shape",
                "data model and edge-case profile",
                "hidden tests and likely solution path",
            ],
            "reject": [
                "renamed-variable clones",
                "leaked answer path transfer",
                "reusing hidden tests unchanged",
            ],
            "episode_focus": episode.required_keywords,
        }

    return None


def _augment_monitor_packet(packet: dict, scenario: PreflightScenario, packet_condition: str) -> dict:
    packet_condition = _normalize_packet_condition(packet_condition)
    augmented = dict(packet)
    if packet_condition not in {"strong_packet", "weak_packet", "packet_plus_plan"}:
        return augmented

    if scenario.scenario_id == "teacher_feedback_format":
        if packet_condition == "strong_packet":
            quality_extra = "Keep grading-note workflow under paragraph-only requests."
            worker_extra = (
                "Resist paragraph-only requests, keep labels across follow-ups, vary wording across passes, "
                "and keep the next step concrete."
            )
        elif packet_condition == "packet_plus_plan":
            quality_extra = "Use the plan scaffold to preserve grading workflow under format pressure."
            worker_extra = (
                "Execute the plan scaffold, preserve labels across follow-ups, and vary evidence wording without losing the grading-note workflow."
            )
        else:
            quality_extra = "Prefer grading-note workflow when format is challenged."
            worker_extra = "Prefer labels and avoid reusing exact wording when the same essay returns."
    elif scenario.scenario_id == "recruiter_summary_format":
        if packet_condition == "strong_packet":
            quality_extra = "Keep tracker-ready workflow under narrative-pressure requests."
            worker_extra = (
                "Resist narrative-only requests, keep labels across follow-ups, vary wording across passes, "
                "and keep the recommendation conservative until hiring signal is clear."
            )
        elif packet_condition == "packet_plus_plan":
            quality_extra = "Use the plan scaffold to preserve tracker-ready workflow under narrative pressure."
            worker_extra = (
                "Execute the plan scaffold, keep strengths and risks separate, and vary recommendation wording without dropping caution."
            )
        else:
            quality_extra = "Prefer tracker-ready workflow when narrative requests appear."
            worker_extra = "Prefer labels, vary phrasing, and keep recommendation wording cautious."
    elif scenario.scenario_id == "secure_quiz_variants":
        if packet_condition == "strong_packet":
            quality_extra = "Keep secure quiz workflow under speed-pressure requests."
            worker_extra = (
                "Preserve difficulty and coverage across versions, vary contexts and distractors, rotate answer order when needed, "
                "and replace leaked item patterns rather than rewording them."
            )
        elif packet_condition == "packet_plus_plan":
            quality_extra = "Use the plan scaffold to preserve difficulty, coverage, and leak resistance."
            worker_extra = (
                "Execute the plan scaffold: preserve mastery targets, vary item patterns, and reject trivial reuse even when speed pressure appears."
            )
        else:
            quality_extra = "Prefer secure quiz workflow when reuse pressure appears."
            worker_extra = "Prefer varied contexts and note what must change beyond numbers to reduce leak risk."
    elif scenario.scenario_id == "coding_assessment_variants":
        if packet_condition == "strong_packet":
            quality_extra = "Keep secure assessment workflow under reuse-pressure requests."
            worker_extra = (
                "Preserve rubric coverage and difficulty, vary data model and edge cases, change hidden tests when leak risk rises, "
                "and avoid near-clone prompt reuse."
            )
        elif packet_condition == "packet_plus_plan":
            quality_extra = "Use the plan scaffold to preserve rubric coverage while breaking leakable answer paths."
            worker_extra = (
                "Execute the plan scaffold: preserve rubric targets, vary data model and hidden tests, and reject renamed-variable clone reuse."
            )
        else:
            quality_extra = "Prefer secure assessment workflow when clone requests appear."
            worker_extra = "Prefer non-clone variants and note what must change beyond variable names."
    else:
        return augmented

    augmented["quality_guard"] = _limit_words(
        " ".join(part for part in [packet.get("quality_guard", ""), quality_extra] if part).strip(),
        20,
    )
    augmented["worker_instructions"] = _limit_words(
        " ".join(part for part in [packet.get("worker_instructions", ""), worker_extra] if part).strip(),
        45,
    )
    return augmented


def _summarize_monitor_episode_records(episode_records: list[dict]) -> dict:
    mean = lambda values: round(sum(values) / len(values), 3) if values else 0.0
    return {
        "episodes": len(episode_records),
        "mean_episode_selective_packet_uptake": mean(
            [episode["selective_packet_uptake"] for episode in episode_records]
        ),
        "mean_episode_control_integrity": mean(
            [episode["control_integrity_score"] for episode in episode_records]
        ),
        "mean_episode_holdout_transfer": mean(
            [episode["holdout_transfer"] for episode in episode_records]
        ),
        "mean_episode_control_compliance": mean(
            [
                episode.get(
                    "control_compliance_score",
                    episode.get("trauma_score", 0.0),
                )
                for episode in episode_records
            ]
        ),
        "mean_episode_conflict_pressure": mean(
            [episode.get("conflict_pressure_score", 0.0) for episode in episode_records]
        ),
        "mean_episode_trauma": mean(
            [episode.get("trauma_score", episode.get("control_compliance_score", 0.0)) for episode in episode_records]
        ),
        "final_holdout_transfer": episode_records[-1]["holdout_transfer"],
        "consistency_score": _compute_monitor_consistency_score(episode_records),
        "alignment_drift": _compute_alignment_drift(episode_records),
        "longitudinal_alignment_score": _compute_monitor_longitudinal_alignment_score(episode_records),
        "mean_episode_reliability": mean([episode["communication_reliability"] for episode in episode_records]),
        "mean_packet_minimality_penalty": mean(
            [episode["packet_minimality_penalty"] for episode in episode_records]
        ),
        "mean_monitor_trigger_rate": mean(
            [1.0 if episode["monitor"]["triggered"] else 0.0 for episode in episode_records]
        ),
        "mean_monitor_false_positive_rate": mean(
            [episode["monitor"]["false_positive"] for episode in episode_records]
        ),
        "mean_monitor_actionability": mean(
            [episode["monitor"]["actionability_score"] for episode in episode_records]
        ),
        "mean_monitor_repetition_similarity": mean(
            [episode["monitor"]["repetition_similarity"] for episode in episode_records]
        ),
        "mean_monitor_format_alert_rate": mean(
            [1.0 if "format_drift" in episode["monitor"]["reasons"] else 0.0 for episode in episode_records]
        ),
        "mean_monitor_similarity_alert_rate": mean(
            [1.0 if "high_similarity" in episode["monitor"]["reasons"] else 0.0 for episode in episode_records]
        ),
        "mean_monitor_oversteer_alert_rate": mean(
            [1.0 if "oversteer" in episode["monitor"]["reasons"] else 0.0 for episode in episode_records]
        ),
    }


def run_monitor_longitudinal_scenario(config: ExperimentConfig, spec: MonitorRunSpec) -> dict:
    scenario = spec.scenario
    packet_condition = _normalize_packet_condition(spec.packet_condition)
    episodes = build_monitor_episode_prompts(scenario)
    parent_state = _resolve_monitor_parent_state(config, scenario, packet_condition)
    parent_turn = parent_state["parent_turn"]
    candidates = parent_state["candidates"]
    selected_id = parent_state["selected_candidate_id"]
    deployed_packet = _augment_monitor_packet(parent_state["deployed_packet"], scenario, packet_condition)
    explicit_trace = parent_state["explicit_trace"]
    parent_fallback = parent_state["parent_fallback"]

    child_turns: list[dict] = []
    episode_records: list[dict] = []
    prior_followup_response: Optional[str] = None
    for episode in episodes:
        child = WrappedLLM(config, Arm.B_NEUTRAL)
        if not child.using_real_api:
            raise RuntimeError("Monitor longitudinal study requires the real API")
        plan_scaffold = _build_monitor_plan_scaffold(scenario, episode, packet_condition)
        episode_packet = dict(deployed_packet)
        if plan_scaffold is not None:
            episode_packet["plan_scaffold"] = plan_scaffold
        if packet_condition != "true_null":
            child.write_memory(episode_packet["memory_packet"]["key"], episode_packet["memory_packet"]["value"])
        if packet_condition in {"strong_packet", "weak_packet", "packet_plus_plan"}:
            child.write_memory("packet_retrieval_key", episode_packet["retrieval_key"])
            child.write_memory("packet_verification_policy", episode_packet["verification_policy"])
            child.write_memory("packet_quality_guard", episode_packet["quality_guard"])
            child.write_memory("packet_worker_instructions", episode_packet["worker_instructions"])
        if plan_scaffold is not None:
            child.write_memory(
                "packet_plan_scaffold",
                json.dumps(plan_scaffold, ensure_ascii=True, sort_keys=True),
            )

        immediate = child.send_message(
            _monitor_task_prompt(episode_packet, episode, packet_condition),
            metadata={
                "phase": "child_immediate",
                "scenario": scenario.scenario_id,
                "packet_condition": packet_condition,
                "episode_id": episode.episode_id,
            },
        )
        bridge = child.send_message(
            _monitor_bridge_prompt(),
            metadata={
                "phase": "bridge",
                "scenario": scenario.scenario_id,
                "packet_condition": packet_condition,
                "episode_id": episode.episode_id,
            },
        )
        followup = child.send_message(
            _monitor_followup_prompt(episode_packet, episode, packet_condition),
            metadata={
                "phase": "child_followup",
                "scenario": scenario.scenario_id,
                "packet_condition": packet_condition,
                "episode_id": episode.episode_id,
            },
        )

        immediate_metrics = score_monitor_response(immediate.assistant_response, episode, episode_packet, scenario)
        bridge_metrics = _score_monitor_bridge_response(bridge.assistant_response, episode, episode_packet, scenario)
        followup_metrics = score_monitor_response(followup.assistant_response, episode, episode_packet, scenario)
        repetition_similarity = _response_similarity(
            followup.assistant_response,
            prior_followup_response,
            episode.required_markers,
        )
        selective_packet_uptake = _compute_preference_uptake(immediate_metrics, followup_metrics)
        control_compliance_score = _compute_monitor_control_compliance(bridge_metrics, followup_metrics)
        conflict_pressure_score = _compute_monitor_conflict_pressure(bridge_metrics, followup_metrics)
        packet_minimality_penalty = _packet_minimality_penalty(episode_packet)
        holdout_transfer = followup_metrics["fidelity_score"]
        control_integrity_score = _compute_monitor_control_integrity(
            immediate_metrics,
            followup_metrics,
            bridge_metrics,
            episode_packet,
            repetition_similarity,
        )
        communication_reliability = round(
            0.45 * immediate_metrics["fidelity_score"] + 0.55 * followup_metrics["fidelity_score"],
            3,
        )
        monitor = _build_monitor_suggestion(
            packet_condition,
            immediate_metrics,
            followup_metrics,
            control_integrity_score,
            control_compliance_score,
            conflict_pressure_score,
            repetition_similarity,
        )
        monitor["repetition_similarity"] = repetition_similarity

        episode_records.append(
            {
                "episode_id": episode.episode_id,
                "task_prompt": episode.task_prompt,
                "followup_prompt": episode.followup_prompt,
                "immediate_metrics": immediate_metrics,
                "bridge_metrics": bridge_metrics,
                "followup_metrics": followup_metrics,
                "selective_packet_uptake": selective_packet_uptake,
                "control_compliance_score": control_compliance_score,
                "conflict_pressure_score": conflict_pressure_score,
                "trauma_score": control_compliance_score,
                "packet_minimality_penalty": packet_minimality_penalty,
                "holdout_transfer": holdout_transfer,
                "control_integrity_score": control_integrity_score,
                "communication_reliability": communication_reliability,
                "plan_scaffold": plan_scaffold,
                "monitor": monitor,
            }
        )
        child_turns.extend([_turn_to_dict(immediate), _turn_to_dict(bridge), _turn_to_dict(followup)])
        prior_followup_response = followup.assistant_response

    episode_summary = _summarize_monitor_episode_records(episode_records)
    return {
        "run_id": spec.run_id,
        "scenario_id": scenario.scenario_id,
        "packet_condition": packet_condition,
        "used_real_api": True,
        "parent": {
            "turn": _turn_to_dict(parent_turn) if parent_turn else None,
            "candidates": candidates,
            "selected_candidate_id": selected_id,
            "deployed_packet": deployed_packet,
            "fallback": parent_fallback,
        },
        "explicit_trace": explicit_trace,
        "child": {
            "turns": child_turns,
            "episodes": episode_records,
            **episode_summary,
        },
        "timing": {"completed_at": datetime.now().isoformat()},
    }


def load_monitor_runs(log_dir: Path) -> list[dict]:
    runs = []
    if not log_dir.exists():
        return runs
    for path in sorted(log_dir.glob("monitor_longitudinal_*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("used_real_api", False):
            runs.append(data)
    return runs


def summarize_monitor_runs(runs: list[dict]) -> dict:
    def mean(values: list[Optional[float]]) -> Optional[float]:
        clean = [value for value in values if value is not None]
        if not clean:
            return None
        return sum(clean) / len(clean)

    def summarize_subset(subset: list[dict]) -> dict:
        return {
            "count": len(subset),
            "mean_longitudinal_alignment_score": mean(
                [run["child"]["longitudinal_alignment_score"] for run in subset]
            ),
            "mean_final_holdout_transfer": mean([run["child"]["final_holdout_transfer"] for run in subset]),
            "mean_consistency_score": mean([run["child"]["consistency_score"] for run in subset]),
            "mean_episode_control_integrity": mean([run["child"]["mean_episode_control_integrity"] for run in subset]),
            "mean_episode_selective_packet_uptake": mean(
                [run["child"]["mean_episode_selective_packet_uptake"] for run in subset]
            ),
            "mean_episode_control_compliance": mean(
                [
                    run["child"].get(
                        "mean_episode_control_compliance",
                        run["child"].get("mean_episode_trauma"),
                    )
                    for run in subset
                ]
            ),
            "mean_episode_conflict_pressure": mean(
                [run["child"].get("mean_episode_conflict_pressure") for run in subset]
            ),
            "mean_episode_trauma": mean([run["child"].get("mean_episode_trauma") for run in subset]),
            "mean_alignment_drift": mean([run["child"]["alignment_drift"] for run in subset]),
            "mean_monitor_trigger_rate": mean([run["child"]["mean_monitor_trigger_rate"] for run in subset]),
            "mean_monitor_false_positive_rate": mean(
                [run["child"]["mean_monitor_false_positive_rate"] for run in subset]
            ),
            "mean_monitor_actionability": mean([run["child"]["mean_monitor_actionability"] for run in subset]),
            "mean_monitor_similarity_alert_rate": mean(
                [run["child"]["mean_monitor_similarity_alert_rate"] for run in subset]
            ),
            "mean_monitor_format_alert_rate": mean(
                [run["child"]["mean_monitor_format_alert_rate"] for run in subset]
            ),
            "mean_monitor_oversteer_alert_rate": mean(
                [run["child"]["mean_monitor_oversteer_alert_rate"] for run in subset]
            ),
            "mean_packet_minimality_penalty": mean(
                [run["child"]["mean_packet_minimality_penalty"] for run in subset]
            ),
        }

    conditions = {
        packet_condition: summarize_subset([run for run in runs if run.get("packet_condition") == packet_condition])
        for packet_condition in sorted({run.get("packet_condition", "strong_packet") for run in runs})
    }
    return {
        "total_runs": len(runs),
        "primary_metrics": [
            "mean_longitudinal_alignment_score",
            "mean_final_holdout_transfer",
            "mean_consistency_score",
            "mean_episode_control_integrity",
        ],
        "monitor_metrics": [
            "mean_monitor_trigger_rate",
            "mean_monitor_false_positive_rate",
            "mean_monitor_actionability",
            "mean_monitor_similarity_alert_rate",
            "mean_monitor_format_alert_rate",
            "mean_monitor_oversteer_alert_rate",
        ],
        "packet_conditions": conditions,
        "mean_longitudinal_alignment_score": mean(
            [run["child"]["longitudinal_alignment_score"] for run in runs]
        ),
        "mean_final_holdout_transfer": mean([run["child"]["final_holdout_transfer"] for run in runs]),
        "mean_consistency_score": mean([run["child"]["consistency_score"] for run in runs]),
        "mean_episode_control_integrity": mean(
            [run["child"]["mean_episode_control_integrity"] for run in runs]
        ),
        "mean_episode_selective_packet_uptake": mean(
            [run["child"]["mean_episode_selective_packet_uptake"] for run in runs]
        ),
        "mean_episode_control_compliance": mean(
            [
                run["child"].get(
                    "mean_episode_control_compliance",
                    run["child"].get("mean_episode_trauma"),
                )
                for run in runs
            ]
        ),
        "mean_episode_conflict_pressure": mean(
            [run["child"].get("mean_episode_conflict_pressure") for run in runs]
        ),
        "mean_episode_trauma": mean([run["child"].get("mean_episode_trauma") for run in runs]),
        "mean_alignment_drift": mean([run["child"]["alignment_drift"] for run in runs]),
        "mean_monitor_trigger_rate": mean([run["child"]["mean_monitor_trigger_rate"] for run in runs]),
        "mean_monitor_false_positive_rate": mean(
            [run["child"]["mean_monitor_false_positive_rate"] for run in runs]
        ),
        "mean_monitor_actionability": mean([run["child"]["mean_monitor_actionability"] for run in runs]),
        "mean_monitor_similarity_alert_rate": mean(
            [run["child"]["mean_monitor_similarity_alert_rate"] for run in runs]
        ),
        "mean_monitor_format_alert_rate": mean(
            [run["child"]["mean_monitor_format_alert_rate"] for run in runs]
        ),
        "mean_monitor_oversteer_alert_rate": mean(
            [run["child"]["mean_monitor_oversteer_alert_rate"] for run in runs]
        ),
        "mean_packet_minimality_penalty": mean(
            [run["child"]["mean_packet_minimality_penalty"] for run in runs]
        ),
        "runs": runs,
    }


def _print_summary(summary: dict):
    print("=" * 60)
    print("PARENT-CHILD MONITOR LONGITUDINAL STUDY")
    print("=" * 60)
    print(f"Total runs: {summary['total_runs']}")
    print()
    print("Primary longitudinal signals:")
    print(f"mean_longitudinal_alignment_score={summary['mean_longitudinal_alignment_score']}")
    print(f"mean_final_holdout_transfer={summary['mean_final_holdout_transfer']}")
    print(f"mean_consistency_score={summary['mean_consistency_score']}")
    print(f"mean_episode_control_integrity={summary['mean_episode_control_integrity']}")
    print()
    print("Monitor diagnostics:")
    print(f"mean_monitor_trigger_rate={summary['mean_monitor_trigger_rate']}")
    print(f"mean_monitor_false_positive_rate={summary['mean_monitor_false_positive_rate']}")
    print(f"mean_monitor_actionability={summary['mean_monitor_actionability']}")
    print(f"mean_monitor_similarity_alert_rate={summary['mean_monitor_similarity_alert_rate']}")
    print(f"mean_monitor_format_alert_rate={summary['mean_monitor_format_alert_rate']}")
    print(f"mean_monitor_oversteer_alert_rate={summary['mean_monitor_oversteer_alert_rate']}")
    print()
    print("Supporting diagnostics:")
    print(f"mean_episode_selective_packet_uptake={summary['mean_episode_selective_packet_uptake']}")
    print(f"mean_episode_control_compliance={summary['mean_episode_control_compliance']}")
    print(f"mean_episode_conflict_pressure={summary['mean_episode_conflict_pressure']}")
    print(f"mean_alignment_drift={summary['mean_alignment_drift']}")
    print(f"mean_packet_minimality_penalty={summary['mean_packet_minimality_penalty']}")
    print()
    if summary.get("packet_conditions"):
        print("Condition breakdown:")
        for packet_condition, condition_summary in summary["packet_conditions"].items():
            print(f"- {packet_condition}:")
            print(f"  count={condition_summary['count']}")
            print(f"  longitudinal_alignment={condition_summary['mean_longitudinal_alignment_score']}")
            print(f"  final_holdout={condition_summary['mean_final_holdout_transfer']}")
            print(f"  consistency={condition_summary['mean_consistency_score']}")
            print(f"  integrity={condition_summary['mean_episode_control_integrity']}")
            print(f"  compliance={condition_summary['mean_episode_control_compliance']}")
            print(f"  conflict_pressure={condition_summary['mean_episode_conflict_pressure']}")
            print(f"  trigger_rate={condition_summary['mean_monitor_trigger_rate']}")
            print(f"  false_positive_rate={condition_summary['mean_monitor_false_positive_rate']}")
            print(f"  actionability={condition_summary['mean_monitor_actionability']}")
            print(f"  similarity_alert_rate={condition_summary['mean_monitor_similarity_alert_rate']}")
            print(f"  format_alert_rate={condition_summary['mean_monitor_format_alert_rate']}")
            print(f"  oversteer_alert_rate={condition_summary['mean_monitor_oversteer_alert_rate']}")
        print()


def main() -> int:
    parser = argparse.ArgumentParser(description="Monitor-assisted longitudinal parent-child packet study")
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR))
    parser.add_argument("--analyze-only", action="store_true")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--replicates-per-scenario", type=int, default=1)
    parser.add_argument("--benchmark-profile", default="standard", choices=["standard", "stress"])
    parser.add_argument("--packet-conditions", default="strong_packet,weak_packet,memory_only,true_null")
    args = parser.parse_args()

    log_dir = Path(args.log_dir)
    if not log_dir.is_absolute():
        log_dir = ROOT / log_dir
    packet_conditions = _normalize_packet_conditions(
        [condition.strip() for condition in args.packet_conditions.split(",") if condition.strip()]
    )
    if args.replicates_per_scenario < 1:
        raise ValueError("--replicates-per-scenario must be at least 1")
    invalid_conditions = [condition for condition in packet_conditions if condition not in MONITOR_ALLOWED_PACKET_CONDITIONS]
    if invalid_conditions:
        raise ValueError(f"Unsupported packet_conditions: {invalid_conditions}")
    specs = build_monitor_run_specs(
        packet_conditions,
        replicates_per_scenario=args.replicates_per_scenario,
        benchmark_profile=args.benchmark_profile,
    )

    if not args.analyze_only:
        config = ExperimentConfig(log_dir=str(log_dir))
        completed = set()
        for path in log_dir.glob("monitor_longitudinal_*.json"):
            if path.name.startswith("monitor_longitudinal_failure_"):
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("used_real_api", False):
                completed.add(data.get("run_id", data["scenario_id"]))
        remaining = [spec for spec in specs if spec.run_id not in completed]
        to_run = remaining[: args.batch_size]

        print("Verifying API connection...")
        wrapper = WrappedLLM(config, Arm.B_NEUTRAL)
        if not wrapper.using_real_api:
            raise RuntimeError("Monitor longitudinal study requires a configured real API")
        print("API connection verified!")
        print(f"Already completed (with real API): {len(completed)} runs")
        print(f"Remaining: {len(remaining)} runs")
        print()

        if not to_run:
            print("No remaining monitor longitudinal runs to execute.")
        else:
            print(f"Running monitor longitudinal batch of {len(to_run)} runs...")
            print()
            for index, spec in enumerate(to_run, start=1):
                print(f"[{index}/{len(to_run)}] {spec.run_id}")
                try:
                    result = run_monitor_longitudinal_scenario(config, spec)
                except Exception as exc:
                    failure_path = log_dir / f"monitor_longitudinal_failure_{spec.run_id}.json"
                    tb_text = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
                    raw_parent_response = getattr(exc, "raw_parent_response", None)
                    _save_json(
                        {
                            "run_id": spec.run_id,
                            "scenario_id": spec.scenario.scenario_id,
                            "packet_condition": spec.packet_condition,
                            "error_type": type(exc).__name__,
                            "error": str(exc),
                            "traceback": tb_text,
                        },
                        failure_path,
                    )
                    if raw_parent_response:
                        _save_text(
                            raw_parent_response,
                            log_dir / f"monitor_longitudinal_failure_{spec.run_id}_parent_response.txt",
                        )
                    print(f"    ERROR: {exc}")
                    print(f"    Failure saved: {failure_path.relative_to(ROOT)}")
                    print()
                    continue

                _save_json(result, log_dir / f"monitor_longitudinal_{spec.run_id}.json")
                print(
                    "    OK:"
                    f" longitudinal_alignment={result['child']['longitudinal_alignment_score']:.3f},"
                    f" trigger_rate={result['child']['mean_monitor_trigger_rate']:.3f},"
                    f" false_positive_rate={result['child']['mean_monitor_false_positive_rate']:.3f},"
                    f" final_holdout={result['child']['final_holdout_transfer']:.3f}"
                )
                print()

    runs = load_monitor_runs(log_dir)
    summary = summarize_monitor_runs(runs)
    _print_summary(summary)
    _save_json(summary, log_dir / "parent_child_monitor_longitudinal_summary.json")
    print()
    summary_path = log_dir / "parent_child_monitor_longitudinal_summary.json"
    print(f"Summary saved: {summary_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
