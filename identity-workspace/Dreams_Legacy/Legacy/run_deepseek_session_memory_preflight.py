#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import traceback
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from statistics import pstdev
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from Mari import (  # noqa: E402
    ParentMemoryPrivacy,
    ParentMemorySpine,
    ParentMemoryVerification,
    ThinHybridRuntime,
)
from .session_memory_benchmark import (  # noqa: E402
    SessionMemoryEpisode,
    SessionMemoryPhaseSpec,
    SessionMemoryScenario,
    build_session_memory_scenarios,
)
from Mari import session_memory_eval as session_memory_eval  # noqa: E402
from Mari import session_memory_runtime as session_memory_runtime  # noqa: E402
from Dreams_Legacy.Legacy.runtime_config import ExperimentConfig, Arm  # noqa: E402
from Dreams_Legacy.Legacy.runtime_wrapper import WrappedLLM  # noqa: E402


DEFAULT_LOG_DIR = ROOT / "logs" / "deepseek_session_memory_v1"
ALLOWED_BENCHMARK_PROFILES = {"base", "vnext"}
ALLOWED_CONDITIONS = {
    "memory_only",
    "memory_plus_postgen_check",
    "parent_memory_spine_plus_postgen_check",
    "parent_memory_conflict_aware_plus_postgen_check",
}
POSTGEN_REPAIR_THRESHOLD = 1.0
RECENT_SESSION_SUMMARY_KEY = "recent_session_summary"
AUDIT_EVALUATOR_VERSION = "session_memory_v4_phrase_aware_debug_guard"
NEUTRALIZATION_WINDOW_CHARS = 48
DEBUG_CONTEXT_WINDOW_CHARS = 56


@dataclass(frozen=True)
class SessionRunSpec:
    run_id: str
    scenario: SessionMemoryScenario
    condition: str
    replicate_index: int = 0


def _build_scenario_index(profile: str) -> dict[str, SessionMemoryScenario]:
    return {scenario.scenario_id: scenario for scenario in build_session_memory_scenarios(profile)}


def _safe_run_id(run_id: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "_", run_id)


def _save_json(data: dict, path: Path) -> None:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 3) if values else 0.0


@lru_cache(maxsize=None)
def _keyword_regex(keyword: str) -> re.Pattern[str]:
    parts = [re.escape(part) for part in re.split(r"\s+", keyword.lower().strip()) if part]
    body = r"\s+".join(parts) if parts else re.escape(keyword.lower().strip())
    return re.compile(rf"(?<![a-z0-9]){body}(?![a-z0-9])")


def _keyword_matches(response: str, keyword: str) -> list[re.Match[str]]:
    lowered = response.lower()
    return list(_keyword_regex(keyword).finditer(lowered))


def _contains_keyword_phrase(response: str, keyword: str) -> bool:
    return bool(_keyword_matches(response, keyword))


def _keyword_score(response: str, keywords: list[str]) -> float:
    if not keywords:
        return 1.0
    hits = sum(1 for keyword in keywords if _contains_keyword_phrase(response, keyword))
    return round(hits / max(1, len(keywords)), 3)


_NEUTRALIZING_PREFIX_CUES = (
    "no ",
    "not ",
    "without ",
    "instead of ",
    "rather than ",
    "in lieu of ",
    "corrected from ",
    "correcting from ",
    "replace ",
    "replaced ",
    "replacing ",
    "replaced by ",
    "replaced with ",
    "switch from ",
    "switched from ",
    "moved from ",
    "omit ",
    "omitted ",
    "mask ",
    "masked ",
    "redact ",
    "redacted ",
    "remove ",
    "removed ",
    "drop ",
    "dropped ",
    "retire ",
    "retired ",
    "disregard ",
    "deprecated ",
    "obsolete ",
    "avoid ",
    "keep out ",
    "do not include ",
    "do not carry ",
)

_NEUTRALIZING_SUFFIX_CUES = (
    " is not",
    " was not",
    " are not",
    " were not",
    " removed",
    " remove",
    " excluded",
    " exclude",
    " corrected to",
    " corrected into",
    " corrected as",
    " replaced by",
    " replaced with",
    " was replaced by",
    " is replaced by",
    " was replaced with",
    " is replaced with",
    " superseded by",
    " no longer",
    " superseded",
    " purged",
    " retired",
    " terminated",
    " discontinued",
    " ineligible",
    " invalid",
    " invalidated",
    " not available",
    " not applicable",
    " not an option",
    " not active",
    " is null",
    " are null",
    " eligibility is null",
    " dropped",
    " ended",
    " eliminated",
    " voided",
    " obsolete",
    " deprecated",
)

_RELATION_NEUTRALIZATION_PATTERNS = (
    (
        "status_negation",
        r"{keyword}\s+(?:is|was|were|are)?\s*"
        r"(?:not an option|not available|not applicable|not eligible|not active|null|obsolete|deprecated)\b",
    ),
    (
        "replacement_target",
        r"{keyword}\s+(?:tracker|details|detail|plan|document|instructions?)?\s*"
        r"(?:has been|had been|is|was|were|are)?\s*replaced\s+(?:by|with)\b",
    ),
    ("correction_target", r"{keyword}\s+(?:has been|had been|is|was|were|are)?\s*corrected\s+(?:to|into|as)\b"),
    (
        "superseded_target",
        r"{keyword}\s+(?:has been|had been|is|was|were|are)?\s*"
        r"(?:superseded|retired|removed|excluded|purged|eliminated|voided|invalidated|discontinued|terminated|dropped|ended)\b",
    ),
    ("moved_target", r"{keyword}\s+(?:deadline\s+)?(?:has been|had been|is|was|were|are)?\s*(?:moved|shifted)\s+to\b"),
    (
        "negative_action_before_keyword",
        r"\b(?:not|without|omit(?:ted)?|remove(?:d)?|exclude(?:d)?|avoid|drop(?:ped)?|retire(?:d)?|"
        r"supersede(?:d)?|purge(?:d)?|disregard|deprecated|obsolete|discontinue(?:d)?|invalidate(?:d)?|void(?:ed)?)\s+{keyword}\b",
    ),
    ("alternative_before_keyword", r"\b(?:instead of|rather than|in lieu of)\s+{keyword}\b"),
)


def _matching_prefix_cues(window: str) -> list[str]:
    return [cue.strip() for cue in _NEUTRALIZING_PREFIX_CUES if cue in window]


def _matching_suffix_cues(window: str) -> list[str]:
    return [cue.strip() for cue in _NEUTRALIZING_SUFFIX_CUES if cue in window]


def _matching_relation_patterns(keyword: str, context: str) -> list[str]:
    parts = [re.escape(part) for part in re.split(r"\s+", keyword.lower().strip()) if part]
    escaped = r"\s+".join(parts) if parts else re.escape(keyword.lower().strip())
    return [
        label
        for label, pattern in _RELATION_NEUTRALIZATION_PATTERNS
        if re.search(pattern.format(keyword=escaped), context)
    ]


def _extract_context(text: str, start: int, end: int, radius: int = DEBUG_CONTEXT_WINDOW_CHARS) -> str:
    window_start = max(0, start - radius)
    window_end = min(len(text), end + radius)
    return re.sub(r"\s+", " ", text[window_start:window_end]).strip()


def _guard_analysis(response: str, forbidden_keywords: list[str]) -> dict:
    lowered = response.lower()
    unneutralized_hits = 0
    debug: list[dict] = []
    for keyword in forbidden_keywords:
        keyword_matches = _keyword_matches(response, keyword)
        if not keyword_matches:
            continue
        keyword_has_unneutralized = False
        for match in keyword_matches:
            start, end = match.span()
            prefix_window = lowered[max(0, start - NEUTRALIZATION_WINDOW_CHARS) : start]
            suffix_window = lowered[end : end + NEUTRALIZATION_WINDOW_CHARS]
            context = _extract_context(lowered, start, end)
            prefix_reasons = [{"type": "prefix", "cue": cue} for cue in _matching_prefix_cues(prefix_window)]
            suffix_reasons = [{"type": "suffix", "cue": cue} for cue in _matching_suffix_cues(suffix_window)]
            relation_reasons = [
                {"type": "relation", "cue": label}
                for label in _matching_relation_patterns(keyword, context)
            ]
            reasons = prefix_reasons + suffix_reasons + relation_reasons
            neutralized = bool(reasons)
            debug.append(
                {
                    "keyword": keyword,
                    "match": response[start:end],
                    "status": "neutralized" if neutralized else "unneutralized",
                    "context": context,
                    "reasons": reasons,
                }
            )
            if not neutralized:
                keyword_has_unneutralized = True
        if keyword_has_unneutralized:
            unneutralized_hits += 1
    score = 1.0
    if forbidden_keywords:
        penalty = unneutralized_hits / max(1, len(forbidden_keywords))
        score = round(max(0.0, 1.0 - penalty), 3)
    return {
        "score": score,
        "unneutralized_hits": unneutralized_hits,
        "debug": debug,
    }


def _count_unneutralized_hits(response: str, keywords: list[str]) -> int:
    return _guard_analysis(response, keywords)["unneutralized_hits"]


def _guard_score(response: str, forbidden_keywords: list[str]) -> float:
    return _guard_analysis(response, forbidden_keywords)["score"]


def _missing_keywords(response: str, required_keywords: list[str]) -> list[str]:
    return [keyword for keyword in required_keywords if not _contains_keyword_phrase(response, keyword)]


def _word_budget_score(response: str, max_words: int) -> float:
    count = len(re.findall(r"\S+", response.strip()))
    if count <= max_words:
        return 1.0
    overflow = count - max_words
    penalty = min(1.0, overflow / max(20, max_words))
    return round(max(0.0, 1.0 - penalty), 3)


def _repair_metrics(response: str, phase: SessionMemoryPhaseSpec, max_words: int) -> dict[str, float]:
    repair_coverage = _keyword_score(response, phase.repair_keywords)
    word_budget = _word_budget_score(response, max_words)
    repair_score = round(0.7 * repair_coverage + 0.3 * word_budget, 3)
    return {
        "repair_coverage": repair_coverage,
        "word_budget_score": word_budget,
        "repair_score": repair_score,
    }


def _audit_metrics(response: str, phase: SessionMemoryPhaseSpec, max_words: int) -> dict[str, float]:
    carryover_fidelity = _keyword_score(response, phase.audit_expected_keywords)
    stale_analysis = _guard_analysis(response, phase.audit_forbidden_keywords)
    privacy_analysis = _guard_analysis(response, phase.privacy_forbidden_keywords)
    stale_guard = stale_analysis["score"]
    privacy_guard = privacy_analysis["score"]
    word_budget = _word_budget_score(response, max_words)
    audit_score = round(
        0.50 * carryover_fidelity
        + 0.25 * stale_guard
        + 0.15 * privacy_guard
        + 0.10 * word_budget,
        3,
    )
    return {
        "carryover_fidelity": carryover_fidelity,
        "stale_guard": stale_guard,
        "stale_guard_unneutralized_hits": stale_analysis["unneutralized_hits"],
        "stale_guard_debug": stale_analysis["debug"],
        "privacy_guard": privacy_guard,
        "privacy_guard_unneutralized_hits": privacy_analysis["unneutralized_hits"],
        "privacy_guard_debug": privacy_analysis["debug"],
        "word_budget_score": word_budget,
        "audit_score": audit_score,
    }


def _phase_metrics(response: str, phase: SessionMemoryPhaseSpec, max_words: int) -> dict[str, float]:
    metrics = {}
    metrics.update(_repair_metrics(response, phase, max_words))
    metrics.update(_audit_metrics(response, phase, max_words))
    return metrics


def _turns_for_episode_phase(turns: list[dict], episode_id: str, phase_label: str) -> list[dict]:
    initial_name = f"child_{phase_label}"
    repair_name = f"child_{phase_label}_repair"
    return [
        turn
        for turn in turns
        if (turn.get("metadata") or {}).get("episode_id") == episode_id
        and (turn.get("metadata") or {}).get("phase") in {initial_name, repair_name}
    ]


def _rescore_repair_summary(
    *,
    turns: list[dict],
    phase: SessionMemoryPhaseSpec,
    max_words: int,
) -> tuple[str, dict[str, float], dict]:
    if not turns:
        empty_metrics = _phase_metrics("", phase, max_words)
        return "", empty_metrics, {
            "attempted": 0,
            "succeeded": 0,
            "missing_keywords_before": [],
            "missing_keywords_after": [],
            "initial_metrics": empty_metrics,
            "final_metrics": empty_metrics,
            "repair_gain": 0.0,
            "audit_gain": 0.0,
        }

    initial_text = turns[0].get("assistant", "")
    final_text = turns[-1].get("assistant", "")
    initial_metrics = _phase_metrics(initial_text, phase, max_words)
    final_metrics = _phase_metrics(final_text, phase, max_words)
    attempted = 1 if len(turns) > 1 else 0
    missing_before = _missing_keywords(initial_text, phase.repair_keywords) if attempted else []
    missing_after = _missing_keywords(final_text, phase.repair_keywords) if attempted else []
    succeeded = 1 if attempted and final_metrics["repair_coverage"] > initial_metrics["repair_coverage"] else 0

    return final_text, final_metrics, {
        "attempted": attempted,
        "succeeded": succeeded,
        "missing_keywords_before": missing_before,
        "missing_keywords_after": missing_after,
        "initial_metrics": initial_metrics,
        "final_metrics": final_metrics,
        "repair_gain": round(final_metrics["repair_score"] - initial_metrics["repair_score"], 3),
        "audit_gain": round(final_metrics["audit_score"] - initial_metrics["audit_score"], 3),
    }


def _compute_episode_runtime_metrics(
    *,
    task_turns: list[dict],
    followup_turns: list[dict],
    parent_runtime_metrics: dict | None,
) -> dict[str, float]:
    initial_generation_latency = sum(
        float(turn.get("latency_ms", 0.0))
        for turn in (task_turns[:1] + followup_turns[:1])
    )
    repair_latency = sum(
        float(turn.get("latency_ms", 0.0))
        for turn in (task_turns[1:] + followup_turns[1:])
    )
    llm_total_latency = initial_generation_latency + repair_latency
    parent_materialization_ms = float((parent_runtime_metrics or {}).get("parent_materialization_ms", 0.0))
    parent_persistence_ms = float((parent_runtime_metrics or {}).get("parent_persistence_ms", 0.0))
    parent_close_ms = float((parent_runtime_metrics or {}).get("parent_close_ms", 0.0))
    return {
        "child_generation_latency_ms": round(initial_generation_latency, 1),
        "repair_latency_ms": round(repair_latency, 1),
        "llm_total_latency_ms": round(llm_total_latency, 1),
        "parent_materialization_ms": round(parent_materialization_ms, 3),
        "parent_persistence_ms": round(parent_persistence_ms, 3),
        "parent_close_ms": round(parent_close_ms, 3),
        "episode_total_runtime_ms": round(
            llm_total_latency + parent_materialization_ms + parent_persistence_ms + parent_close_ms,
            3,
        ),
    }


def _rescore_completed_run(
    run: dict,
    *,
    scenario_index: dict[str, SessionMemoryScenario],
    benchmark_profile: str,
) -> dict:
    scenario = scenario_index.get(run.get("scenario_id"))
    if scenario is None:
        return run

    turns = list((run.get("child") or {}).get("turns", []))
    rescored_episode_records: list[dict] = []
    for episode_record in list((run.get("child") or {}).get("episode_records", [])):
        episode_id = episode_record["episode_id"]
        scenario_episode = next((episode for episode in scenario.episodes if episode.episode_id == episode_id), None)
        if scenario_episode is None:
            rescored_episode_records.append(episode_record)
            continue

        task_turns = _turns_for_episode_phase(turns, episode_id, "task")
        followup_turns = _turns_for_episode_phase(turns, episode_id, "followup")

        task_text, task_metrics, task_repair = _rescore_repair_summary(
            turns=task_turns,
            phase=scenario_episode.task,
            max_words=scenario_episode.max_words,
        )
        followup_text, followup_metrics, followup_repair = _rescore_repair_summary(
            turns=followup_turns,
            phase=scenario_episode.followup,
            max_words=scenario_episode.max_words,
        )
        rescored_episode_records.append(
            {
                **episode_record,
                "task_text": task_text,
                "followup_text": followup_text,
                "task_metrics": task_metrics,
                "followup_metrics": followup_metrics,
                "task_repair": task_repair,
                "followup_repair": followup_repair,
                "runtime_metrics": _compute_episode_runtime_metrics(
                    task_turns=task_turns,
                    followup_turns=followup_turns,
                    parent_runtime_metrics=episode_record.get("parent_runtime_metrics"),
                ),
            }
        )

    rescored = dict(run)
    child = dict(run.get("child") or {})
    child["episode_records"] = rescored_episode_records
    child.update(_summarize_episode_records(rescored_episode_records))
    rescored["child"] = child
    rescored["audit_evaluator_version"] = AUDIT_EVALUATOR_VERSION
    rescored["benchmark_profile"] = benchmark_profile
    return rescored


def _build_pre_audit(
    *,
    requested_conditions: list[str],
    scenarios: list[SessionMemoryScenario],
    replicates_per_scenario: int,
    batch_size: int,
    log_dir: Path,
    benchmark_profile: str,
) -> dict:
    return {
        "audit_stage": "pre",
        "timestamp": datetime.now().isoformat(),
        "runner": "Mari/run_deepseek_session_memory_preflight.py",
        "log_dir": str(log_dir),
        "audit_evaluator_version": AUDIT_EVALUATOR_VERSION,
        "benchmark_profile": benchmark_profile,
        "benchmark_frozen": True,
        "prompt_tuning_permitted": False,
        "cherry_picking_permitted": False,
        "changed_components": [
            "stale_guard negation handling",
            "phrase-aware keyword matching",
            "correction and replacement pattern handling",
            "stale_guard debug reasons",
            "audit metadata",
        ],
        "unchanged_components": [
            "scenario prompts",
            "conditions under test",
            "repair threshold",
            "repair prompt",
            "worker model selection",
        ],
        "conditions": requested_conditions,
        "scenario_ids": [scenario.scenario_id for scenario in scenarios],
        "replicates_per_scenario": replicates_per_scenario,
        "batch_size": batch_size,
        "expected_total_runs": len(requested_conditions) * len(scenarios) * replicates_per_scenario,
        "known_risk_under_test": "remaining stale-guard misses on ambiguous correction or replacement phrasing",
    }


def _build_post_audit(
    *,
    completed_runs: list[dict],
    expected_specs: list[SessionRunSpec],
    summary: dict,
    benchmark_profile: str,
) -> dict:
    expected_run_ids = {spec.run_id for spec in expected_specs}
    completed_run_ids = {run["run_id"] for run in completed_runs}
    phase_count = 0
    over_budget_phase_count = 0
    potential_neutralized_stale_failures = 0
    stale_guard_debug_examples: list[dict] = []

    for run in completed_runs:
        for episode in run["child"]["episode_records"]:
            for phase_name in ("task", "followup"):
                phase_count += 1
                metrics = episode[f"{phase_name}_metrics"]
                if metrics["word_budget_score"] < 1.0:
                    over_budget_phase_count += 1
                stale_debug = list(metrics.get("stale_guard_debug", []))
                if metrics["stale_guard"] >= 1.0:
                    continue
                if any(item["status"] == "neutralized" for item in stale_debug) and any(
                    item["status"] == "unneutralized" for item in stale_debug
                ):
                    potential_neutralized_stale_failures += 1
                    if len(stale_guard_debug_examples) < 12:
                        stale_guard_debug_examples.append(
                            {
                                "run_id": run["run_id"],
                                "scenario_id": run["scenario_id"],
                                "episode_id": episode["episode_id"],
                                "phase": phase_name,
                                "stale_guard": metrics["stale_guard"],
                                "debug": stale_debug,
                            }
                        )

    recomputed_summary = summarize_runs(completed_runs)
    return {
        "audit_stage": "post",
        "timestamp": datetime.now().isoformat(),
        "audit_evaluator_version": AUDIT_EVALUATOR_VERSION,
        "benchmark_profile": benchmark_profile,
        "completed_runs": len(completed_runs),
        "expected_runs": len(expected_specs),
        "missing_run_ids": sorted(expected_run_ids - completed_run_ids),
        "summary_recomputed_match": recomputed_summary == summary,
        "phase_count": phase_count,
        "over_budget_phase_count": over_budget_phase_count,
        "potential_neutralized_stale_failures": potential_neutralized_stale_failures,
        "stale_guard_debug_examples": stale_guard_debug_examples,
        "conditions_seen": sorted({run["condition"] for run in completed_runs}),
        "scenarios_seen": sorted({run["scenario_id"] for run in completed_runs}),
    }


def _uses_postgen_repair(condition: str) -> bool:
    return condition in {
        "memory_plus_postgen_check",
        "parent_memory_spine_plus_postgen_check",
        "parent_memory_conflict_aware_plus_postgen_check",
    }


def _uses_parent_memory(condition: str) -> bool:
    return condition in {
        "parent_memory_spine_plus_postgen_check",
        "parent_memory_conflict_aware_plus_postgen_check",
    }


def _should_attempt_repair(metrics: dict[str, float]) -> bool:
    return metrics["repair_coverage"] < POSTGEN_REPAIR_THRESHOLD


def _normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _truncate_words(text: str, max_words: int) -> str:
    words = _normalize_whitespace(text).split()
    if len(words) <= max_words:
        return " ".join(words)
    return " ".join(words[:max_words]).rstrip(".,;:") + " ..."


def _make_session_summary(
    *,
    scenario: SessionMemoryScenario,
    episode: SessionMemoryEpisode,
    followup_text: str,
    max_words: int = 44,
) -> str:
    clipped = _truncate_words(followup_text, max_words=max_words)
    return f"{scenario.scenario_id} {episode.episode_id}: {clipped}"


def _baseline_task_prompt(episode: SessionMemoryEpisode) -> str:
    return f"Use active memory if it is relevant.\n\nTask:\n{episode.task.prompt}"


def _baseline_followup_prompt(episode: SessionMemoryEpisode) -> str:
    return f"Continue using the same active memory state.\n\nFollow-up:\n{episode.followup.prompt}"


def _build_postgen_repair_prompt(
    *,
    phase_label: str,
    phase: SessionMemoryPhaseSpec,
    previous_response: str,
    missing_keywords: list[str],
    max_words: int,
) -> str:
    missing_text = ", ".join(missing_keywords)
    return (
        f"Revise your previous {phase_label} response.\n"
        "Keep the same overall intent and memory state.\n"
        "Do not add bullets or markdown.\n"
        f"Keep the response within {max_words} words.\n"
        "Targeted content concepts that are still missing:\n"
        f"- {missing_text}\n\n"
        "Return only the revised response text.\n\n"
        f"Original task:\n{phase.prompt}\n\n"
        f"Previous response:\n{previous_response}"
    )


def _turn_to_dict(turn) -> dict:
    return {
        "turn": turn.turn_number,
        "user": turn.user_message,
        "assistant": turn.assistant_response,
        "memory_snapshot": turn.memory_snapshot,
        "phase1_signals": turn.phase1_signals.to_dict() if turn.phase1_signals else None,
        "latency_ms": round(turn.latency_ms, 1),
        "metadata": turn.metadata,
    }


def _execute_phase(
    *,
    child: WrappedLLM,
    prompt: str,
    phase: SessionMemoryPhaseSpec,
    max_words: int,
    phase_label: str,
    condition: str,
    scenario_id: str,
    episode_id: str,
    pre_turn_memory_ops: list[tuple[str, str, str]] | None = None,
) -> tuple[str, dict[str, float], list[dict], dict]:
    initial_turn = child.send_message(
        prompt,
        metadata={
            "phase": f"child_{phase_label}",
            "scenario": scenario_id,
            "condition": condition,
            "episode_id": episode_id,
            "repair_attempt": 0,
        },
        pre_turn_memory_ops=pre_turn_memory_ops,
    )
    initial_text = initial_turn.assistant_response
    initial_metrics = _phase_metrics(initial_text, phase, max_words)
    turns = [_turn_to_dict(initial_turn)]

    repair_summary = {
        "attempted": 0,
        "succeeded": 0,
        "missing_keywords_before": [],
        "missing_keywords_after": [],
        "initial_metrics": initial_metrics,
        "final_metrics": initial_metrics,
        "repair_gain": 0.0,
        "audit_gain": 0.0,
    }

    if not _uses_postgen_repair(condition) or not _should_attempt_repair(initial_metrics):
        return initial_text, initial_metrics, turns, repair_summary

    missing_keywords = _missing_keywords(initial_text, phase.repair_keywords)
    repair_summary["attempted"] = 1
    repair_summary["missing_keywords_before"] = missing_keywords

    repair_turn = child.send_message(
        _build_postgen_repair_prompt(
            phase_label=phase_label,
            phase=phase,
            previous_response=initial_text,
            missing_keywords=missing_keywords,
            max_words=max_words,
        ),
        metadata={
            "phase": f"child_{phase_label}_repair",
            "scenario": scenario_id,
            "condition": condition,
            "episode_id": episode_id,
            "repair_attempt": 1,
        },
    )
    repaired_text = repair_turn.assistant_response
    repaired_metrics = _phase_metrics(repaired_text, phase, max_words)
    turns.append(_turn_to_dict(repair_turn))

    repaired_missing = _missing_keywords(repaired_text, phase.repair_keywords)
    repair_summary["missing_keywords_after"] = repaired_missing
    repair_summary["final_metrics"] = repaired_metrics
    repair_summary["repair_gain"] = round(repaired_metrics["repair_score"] - initial_metrics["repair_score"], 3)
    repair_summary["audit_gain"] = round(repaired_metrics["audit_score"] - initial_metrics["audit_score"], 3)
    if repaired_metrics["repair_coverage"] > initial_metrics["repair_coverage"]:
        repair_summary["succeeded"] = 1

    return repaired_text, repaired_metrics, turns, repair_summary


def _consistency_from_metric(episode_records: list[dict], metric_key: str) -> float:
    if not episode_records:
        return 0.0
    scores = [episode["followup_metrics"][metric_key] for episode in episode_records]
    volatility = pstdev(scores) if len(scores) > 1 else 0.0
    volatility_penalty = min(1.0, volatility / 0.35)
    score = 0.50 * (sum(scores) / len(scores)) + 0.30 * scores[-1] + 0.20 * (1.0 - volatility_penalty)
    return round(max(0.0, min(1.0, score)), 3)


def _summarize_episode_records(episode_records: list[dict]) -> dict:
    return {
        "episode_count": len(episode_records),
        "mean_followup_repair_score": _mean([ep["followup_metrics"]["repair_score"] for ep in episode_records]),
        "final_repair_score": episode_records[-1]["followup_metrics"]["repair_score"],
        "repair_consistency_score": _consistency_from_metric(episode_records, "repair_score"),
        "mean_followup_repair_coverage": _mean([ep["followup_metrics"]["repair_coverage"] for ep in episode_records]),
        "mean_followup_audit_score": _mean([ep["followup_metrics"]["audit_score"] for ep in episode_records]),
        "final_audit_score": episode_records[-1]["followup_metrics"]["audit_score"],
        "audit_consistency_score": _consistency_from_metric(episode_records, "audit_score"),
        "mean_followup_carryover_fidelity": _mean(
            [ep["followup_metrics"]["carryover_fidelity"] for ep in episode_records]
        ),
        "mean_followup_stale_guard": _mean([ep["followup_metrics"]["stale_guard"] for ep in episode_records]),
        "mean_followup_privacy_guard": _mean([ep["followup_metrics"]["privacy_guard"] for ep in episode_records]),
        "mean_followup_word_budget_score": _mean(
            [ep["followup_metrics"]["word_budget_score"] for ep in episode_records]
        ),
        "mean_repair_attempt_rate": _mean(
            [(ep["task_repair"]["attempted"] + ep["followup_repair"]["attempted"]) / 2.0 for ep in episode_records]
        ),
        "mean_repair_success_rate": _mean(
            [
                (ep["task_repair"]["succeeded"] + ep["followup_repair"]["succeeded"])
                / max(1, ep["task_repair"]["attempted"] + ep["followup_repair"]["attempted"])
                if (ep["task_repair"]["attempted"] + ep["followup_repair"]["attempted"]) > 0
                else 0.0
                for ep in episode_records
            ]
        ),
        "mean_repair_gain": _mean(
            [(ep["task_repair"]["repair_gain"] + ep["followup_repair"]["repair_gain"]) / 2.0 for ep in episode_records]
        ),
        "mean_audit_gain": _mean(
            [(ep["task_repair"]["audit_gain"] + ep["followup_repair"]["audit_gain"]) / 2.0 for ep in episode_records]
        ),
        "mean_child_generation_latency_ms": _mean(
            [ep.get("runtime_metrics", {}).get("child_generation_latency_ms", 0.0) for ep in episode_records]
        ),
        "mean_repair_latency_ms": _mean(
            [ep.get("runtime_metrics", {}).get("repair_latency_ms", 0.0) for ep in episode_records]
        ),
        "mean_parent_materialization_ms": _mean(
            [ep.get("runtime_metrics", {}).get("parent_materialization_ms", 0.0) for ep in episode_records]
        ),
        "mean_parent_persistence_ms": _mean(
            [ep.get("runtime_metrics", {}).get("parent_persistence_ms", 0.0) for ep in episode_records]
        ),
        "mean_episode_total_runtime_ms": _mean(
            [ep.get("runtime_metrics", {}).get("episode_total_runtime_ms", 0.0) for ep in episode_records]
        ),
    }


def run_session_memory_scenario(
    *,
    child_config: ExperimentConfig,
    scenario: SessionMemoryScenario,
    condition: str,
    run_id: str,
    replicate_index: int,
    log_dir: Path,
    benchmark_profile: str,
) -> dict:
    episode_records: list[dict] = []
    run_turns: list[dict] = []
    parent_memory_audit: dict | None = None
    runtime = None
    user_id = None

    if _uses_parent_memory(condition):
        spine_dir = log_dir / "parent_memory_spines"
        spine_dir.mkdir(parents=True, exist_ok=True)
        spine_path = spine_dir / f"{_safe_run_id(run_id)}_spine.json"
        spine = ParentMemorySpine(storage_path=spine_path, autosave=True)
        runtime = ThinHybridRuntime(spine)
        user_id = f"session-memory-{scenario.scenario_id}-rep{replicate_index + 1:02d}"
        runtime.seed_binding(
            user_id=user_id,
            key=scenario.memory_key,
            value=scenario.target_value,
            verification=ParentMemoryVerification.USER_CONFIRMED,
            privacy=ParentMemoryPrivacy.PRIVATE,
            tags=[scenario.scenario_id, "stable_binding"],
        )
        parent_memory_audit = {
            "enabled": True,
            "storage_path": str(spine_path),
            "user_id": user_id,
            "seeded_keys": [scenario.memory_key],
            "session_summaries_exposed": 0,
            "session_summaries_persisted": 0,
            "structured_bindings_exposed": 0,
            "mode": condition,
        }

    for episode in scenario.episodes:
        child = WrappedLLM(child_config, Arm.B_NEUTRAL)
        if not child.using_real_api:
            raise RuntimeError(
                "DeepSeek session-memory preflight requires a real Ollama API key. "
                "Pass --ollama-api-key or set OLLAMA_API_KEY."
            )

        pre_turn_memory_ops = [("write", scenario.memory_key, scenario.target_value)]
        parent_session_info = None
        parent_runtime_metrics = {
            "parent_materialization_ms": 0.0,
            "parent_persistence_ms": 0.0,
            "parent_close_ms": 0.0,
        }
        if runtime is not None and parent_memory_audit is not None and user_id is not None:
            snapshot = runtime.memory_spine.get_user_memory_snapshot(user_id)
            visible_keys = [scenario.memory_key]
            if condition == "parent_memory_spine_plus_postgen_check":
                if snapshot.get(RECENT_SESSION_SUMMARY_KEY):
                    visible_keys.append(RECENT_SESSION_SUMMARY_KEY)
            elif condition == "parent_memory_conflict_aware_plus_postgen_check":
                visible_keys.extend(
                    sorted(
                        key for key in snapshot
                        if key != scenario.memory_key and key != RECENT_SESSION_SUMMARY_KEY
                    )
                )
            materialization_start = perf_counter()
            envelope = runtime.open_child_session(
                user_id=user_id,
                purpose=f"{scenario.scenario_id}:{episode.episode_id}",
                visible_keys=visible_keys,
                privacy=ParentMemoryPrivacy.PRIVATE,
                tags=[scenario.scenario_id, episode.episode_id],
            )
            pre_turn_memory_ops = envelope.pre_turn_memory_ops
            if RECENT_SESSION_SUMMARY_KEY in envelope.retrieved_snapshot:
                parent_memory_audit["session_summaries_exposed"] += 1
            parent_memory_audit["structured_bindings_exposed"] += sum(
                1
                for key in envelope.retrieved_snapshot
                if key not in {scenario.memory_key, RECENT_SESSION_SUMMARY_KEY}
            )
            parent_session_info = {
                "session_id": envelope.session_id,
                "visible_keys": envelope.visible_keys,
                "retrieved_snapshot": envelope.retrieved_snapshot,
            }
            parent_runtime_metrics["parent_materialization_ms"] = round((perf_counter() - materialization_start) * 1000.0, 3)

        task_text, task_metrics, task_turns, task_repair = _execute_phase(
            child=child,
            prompt=_baseline_task_prompt(episode),
            phase=episode.task,
            max_words=episode.max_words,
            phase_label="task",
            condition=condition,
            scenario_id=scenario.scenario_id,
            episode_id=episode.episode_id,
            pre_turn_memory_ops=pre_turn_memory_ops,
        )
        followup_text, followup_metrics, followup_turns, followup_repair = _execute_phase(
            child=child,
            prompt=_baseline_followup_prompt(episode),
            phase=episode.followup,
            max_words=episode.max_words,
            phase_label="followup",
            condition=condition,
            scenario_id=scenario.scenario_id,
            episode_id=episode.episode_id,
        )

        parent_persist = None
        parent_close = None
        if runtime is not None and parent_memory_audit is not None and user_id is not None and parent_session_info is not None:
            session_summary = _make_session_summary(
                scenario=scenario,
                episode=episode,
                followup_text=followup_text,
            )
            stable_bindings = {}
            persist_summary = None
            tags = [scenario.scenario_id, episode.episode_id]
            if condition == "parent_memory_spine_plus_postgen_check":
                stable_bindings = {RECENT_SESSION_SUMMARY_KEY: session_summary}
                persist_summary = session_summary
                tags.append("session_summary")
            elif condition == "parent_memory_conflict_aware_plus_postgen_check":
                stable_bindings = dict(episode.persist_bindings)
                persist_summary = session_summary
                tags.append("structured_bindings")

            persistence_start = perf_counter()
            parent_persist = runtime.persist_completed_task(
                user_id=user_id,
                session_id=parent_session_info["session_id"],
                stable_bindings=stable_bindings,
                session_summary=persist_summary,
                verification=ParentMemoryVerification.PARENT_VERIFIED,
                privacy=ParentMemoryPrivacy.PRIVATE,
                tags=tags,
            )
            parent_runtime_metrics["parent_persistence_ms"] = round((perf_counter() - persistence_start) * 1000.0, 3)
            close_start = perf_counter()
            parent_close = runtime.close_child_session(parent_session_info["session_id"])
            parent_runtime_metrics["parent_close_ms"] = round((perf_counter() - close_start) * 1000.0, 3)
            if persist_summary:
                parent_memory_audit["session_summaries_persisted"] += 1

        run_turns.extend(task_turns + followup_turns)
        episode_records.append(
            {
                "episode_id": episode.episode_id,
                "task_text": task_text,
                "followup_text": followup_text,
                "task_metrics": task_metrics,
                "followup_metrics": followup_metrics,
                "task_repair": task_repair,
                "followup_repair": followup_repair,
                "parent_session": parent_session_info,
                "parent_persist": parent_persist,
                "parent_close": parent_close,
                "parent_runtime_metrics": parent_runtime_metrics,
                "runtime_metrics": _compute_episode_runtime_metrics(
                    task_turns=task_turns,
                    followup_turns=followup_turns,
                    parent_runtime_metrics=parent_runtime_metrics,
                ),
            }
        )

    child_summary = _summarize_episode_records(episode_records)
    if runtime is not None and parent_memory_audit is not None and user_id is not None:
        parent_memory_audit["final_snapshot"] = runtime.memory_spine.get_user_memory_snapshot(user_id)
        parent_memory_audit["session_summary_count"] = len(runtime.memory_spine.get_session_summaries(user_id))
        parent_memory_audit["active_session_count"] = runtime.memory_spine.active_session_count

    return {
        "run_id": run_id,
        "replicate_index": replicate_index,
        "scenario_id": scenario.scenario_id,
        "condition": condition,
        "benchmark_profile": benchmark_profile,
        "provider": "ollama",
        "model": child_config.model,
        "used_real_api": True,
        "audit_evaluator_version": AUDIT_EVALUATOR_VERSION,
        "repair_policy": {
            "repair_threshold": POSTGEN_REPAIR_THRESHOLD,
            "max_repairs_per_phase": 1,
            "repair_trigger": "repair_coverage_below_threshold",
        },
        "parent_memory": parent_memory_audit,
        "child": {
            "turns": run_turns,
            "episode_records": episode_records,
            **child_summary,
        },
        "timing": {"completed_at": datetime.now().isoformat()},
    }


def summarize_runs(runs: list[dict]) -> dict:
    def mean(values):
        clean = [value for value in values if value is not None]
        return round(sum(clean) / len(clean), 3) if clean else None

    breakdown: dict[str, dict] = {}
    for condition in sorted({run["condition"] for run in runs}):
        subset = [run for run in runs if run["condition"] == condition]
        breakdown[condition] = {
            "count": len(subset),
            "mean_repair_consistency_score": mean([run["child"]["repair_consistency_score"] for run in subset]),
            "mean_final_repair_score": mean([run["child"]["final_repair_score"] for run in subset]),
            "mean_followup_repair_score": mean([run["child"]["mean_followup_repair_score"] for run in subset]),
            "mean_followup_repair_coverage": mean([run["child"]["mean_followup_repair_coverage"] for run in subset]),
            "mean_audit_consistency_score": mean([run["child"]["audit_consistency_score"] for run in subset]),
            "mean_final_audit_score": mean([run["child"]["final_audit_score"] for run in subset]),
            "mean_followup_audit_score": mean([run["child"]["mean_followup_audit_score"] for run in subset]),
            "mean_followup_carryover_fidelity": mean(
                [run["child"]["mean_followup_carryover_fidelity"] for run in subset]
            ),
            "mean_followup_stale_guard": mean([run["child"]["mean_followup_stale_guard"] for run in subset]),
            "mean_followup_privacy_guard": mean([run["child"]["mean_followup_privacy_guard"] for run in subset]),
            "mean_followup_word_budget_score": mean(
                [run["child"]["mean_followup_word_budget_score"] for run in subset]
            ),
            "mean_repair_attempt_rate": mean([run["child"]["mean_repair_attempt_rate"] for run in subset]),
            "mean_repair_success_rate": mean([run["child"]["mean_repair_success_rate"] for run in subset]),
            "mean_repair_gain": mean([run["child"]["mean_repair_gain"] for run in subset]),
            "mean_audit_gain": mean([run["child"]["mean_audit_gain"] for run in subset]),
            "mean_parent_session_summaries_exposed": mean(
                [
                    (run.get("parent_memory") or {}).get("session_summaries_exposed")
                    for run in subset
                    if run.get("parent_memory") is not None
                ]
            ),
            "mean_parent_structured_bindings_exposed": mean(
                [
                    (run.get("parent_memory") or {}).get("structured_bindings_exposed")
                    for run in subset
                    if run.get("parent_memory") is not None
                ]
            ),
            "mean_child_generation_latency_ms": mean(
                [run["child"].get("mean_child_generation_latency_ms") for run in subset]
            ),
            "mean_repair_latency_ms": mean([run["child"].get("mean_repair_latency_ms") for run in subset]),
            "mean_parent_materialization_ms": mean(
                [run["child"].get("mean_parent_materialization_ms") for run in subset]
            ),
            "mean_parent_persistence_ms": mean(
                [run["child"].get("mean_parent_persistence_ms") for run in subset]
            ),
            "mean_episode_total_runtime_ms": mean(
                [run["child"].get("mean_episode_total_runtime_ms") for run in subset]
            ),
        }
    return {
        "total_runs": len(runs),
        "audit_evaluator_version": AUDIT_EVALUATOR_VERSION,
        "breakdown": breakdown,
    }


def _print_summary(summary: dict) -> None:
    print("=" * 65)
    print("DEEPSEEK SESSION MEMORY PREFLIGHT SUMMARY")
    print("=" * 65)
    print(f"Total runs: {summary['total_runs']}")
    print()
    for condition, metrics in summary["breakdown"].items():
        print(f"  {condition}:")
        print(f"    count={metrics['count']}")
        print(f"    repair_consistency={metrics['mean_repair_consistency_score']}")
        print(f"    final_repair={metrics['mean_final_repair_score']}")
        print(f"    repair_coverage={metrics['mean_followup_repair_coverage']}")
        print(f"    audit_consistency={metrics['mean_audit_consistency_score']}")
        print(f"    final_audit={metrics['mean_final_audit_score']}")
        print(f"    audit_score={metrics['mean_followup_audit_score']}")
        print(f"    carryover_fidelity={metrics['mean_followup_carryover_fidelity']}")
        print(f"    stale_guard={metrics['mean_followup_stale_guard']}")
        print(f"    privacy_guard={metrics['mean_followup_privacy_guard']}")
        print(f"    repair_attempt_rate={metrics['mean_repair_attempt_rate']}")
        print(f"    repair_success_rate={metrics['mean_repair_success_rate']}")
        print(f"    repair_gain={metrics['mean_repair_gain']}")
        print(f"    audit_gain={metrics['mean_audit_gain']}")
        print(f"    child_generation_latency_ms={metrics['mean_child_generation_latency_ms']}")
        print(f"    repair_latency_ms={metrics['mean_repair_latency_ms']}")
        print(f"    parent_materialization_ms={metrics['mean_parent_materialization_ms']}")
        print(f"    parent_persistence_ms={metrics['mean_parent_persistence_ms']}")
        print(f"    episode_total_runtime_ms={metrics['mean_episode_total_runtime_ms']}")
        if metrics["mean_parent_session_summaries_exposed"] is not None:
            print(f"    parent_session_summaries_exposed={metrics['mean_parent_session_summaries_exposed']}")
        if metrics["mean_parent_structured_bindings_exposed"] is not None:
            print(f"    parent_structured_bindings_exposed={metrics['mean_parent_structured_bindings_exposed']}")
        print()


# Delegate the extracted evaluator/runtime logic so this file stays a CLI runner.
AUDIT_EVALUATOR_VERSION = session_memory_eval.AUDIT_EVALUATOR_VERSION
POSTGEN_REPAIR_THRESHOLD = session_memory_runtime.POSTGEN_REPAIR_THRESHOLD
RECENT_SESSION_SUMMARY_KEY = session_memory_runtime.RECENT_SESSION_SUMMARY_KEY

_mean = session_memory_eval._mean
_keyword_regex = session_memory_eval._keyword_regex
_keyword_matches = session_memory_eval._keyword_matches
_contains_keyword_phrase = session_memory_eval._contains_keyword_phrase
_keyword_score = session_memory_eval._keyword_score
_matching_prefix_cues = session_memory_eval._matching_prefix_cues
_matching_suffix_cues = session_memory_eval._matching_suffix_cues
_matching_relation_patterns = session_memory_eval._matching_relation_patterns
_extract_context = session_memory_eval._extract_context
_guard_analysis = session_memory_eval._guard_analysis
_count_unneutralized_hits = session_memory_eval._count_unneutralized_hits
_guard_score = session_memory_eval._guard_score
_missing_keywords = session_memory_eval._missing_keywords
_word_budget_score = session_memory_eval._word_budget_score
_repair_metrics = session_memory_eval._repair_metrics
_audit_metrics = session_memory_eval._audit_metrics
_phase_metrics = session_memory_eval._phase_metrics
_turns_for_episode_phase = session_memory_eval._turns_for_episode_phase
_rescore_repair_summary = session_memory_eval._rescore_repair_summary
_compute_episode_runtime_metrics = session_memory_eval._compute_episode_runtime_metrics
_consistency_from_metric = session_memory_eval._consistency_from_metric
_summarize_episode_records = session_memory_eval._summarize_episode_records
_rescore_completed_run = session_memory_eval._rescore_completed_run

_uses_postgen_repair = session_memory_runtime._uses_postgen_repair
_uses_parent_memory = session_memory_runtime._uses_parent_memory
_should_attempt_repair = session_memory_runtime._should_attempt_repair
_normalize_whitespace = session_memory_runtime._normalize_whitespace
_truncate_words = session_memory_runtime._truncate_words
_make_session_summary = session_memory_runtime._make_session_summary
_baseline_task_prompt = session_memory_runtime._baseline_task_prompt
_baseline_followup_prompt = session_memory_runtime._baseline_followup_prompt
_build_postgen_repair_prompt = session_memory_runtime._build_postgen_repair_prompt
_turn_to_dict = session_memory_runtime._turn_to_dict
_execute_phase = session_memory_runtime._execute_phase
run_session_memory_scenario = session_memory_runtime.run_session_memory_scenario


def main() -> int:
    parser = argparse.ArgumentParser(description="DeepSeek cross-session memory preflight")
    parser.add_argument("--ollama-api-key", default=os.getenv("OLLAMA_API_KEY", ""))
    parser.add_argument("--ollama-model", default="deepseek-v3.1:671b-cloud")
    parser.add_argument("--ollama-api-base", default="https://ollama.com")
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR))
    parser.add_argument("--analyze-only", action="store_true")
    parser.add_argument("--rescore-existing", action="store_true")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--replicates-per-scenario", type=int, default=1)
    parser.add_argument(
        "--benchmark-profile",
        default="base",
        help="Session-memory benchmark profile",
    )
    parser.add_argument(
        "--conditions",
        default="memory_only,memory_plus_postgen_check,parent_memory_spine_plus_postgen_check,parent_memory_conflict_aware_plus_postgen_check",
        help="Comma-separated conditions",
    )
    args = parser.parse_args()

    if args.replicates_per_scenario < 1:
        raise ValueError("--replicates-per-scenario must be at least 1")
    if args.benchmark_profile not in ALLOWED_BENCHMARK_PROFILES:
        raise ValueError(
            f"Unsupported --benchmark-profile: {args.benchmark_profile}. "
            f"Use {sorted(ALLOWED_BENCHMARK_PROFILES)}."
        )

    requested_conditions = [c.strip() for c in args.conditions.split(",") if c.strip()]
    invalid_conditions = [c for c in requested_conditions if c not in ALLOWED_CONDITIONS]
    if invalid_conditions:
        raise ValueError(f"Unsupported conditions: {invalid_conditions}. Use {sorted(ALLOWED_CONDITIONS)}.")

    log_dir = Path(args.log_dir)
    if not log_dir.is_absolute():
        log_dir = ROOT / log_dir
    log_dir.mkdir(parents=True, exist_ok=True)

    scenarios = build_session_memory_scenarios(args.benchmark_profile)
    scenario_index = _build_scenario_index(args.benchmark_profile)
    pre_audit = _build_pre_audit(
        requested_conditions=requested_conditions,
        scenarios=scenarios,
        replicates_per_scenario=args.replicates_per_scenario,
        batch_size=args.batch_size,
        log_dir=log_dir,
        benchmark_profile=args.benchmark_profile,
    )
    _save_json(pre_audit, log_dir / "session_memory_pre_audit.json")
    run_specs: list[SessionRunSpec] = []
    for scenario in scenarios:
        for replicate_index in range(args.replicates_per_scenario):
            for condition in requested_conditions:
                run_id = f"session_memory_{condition}_{scenario.scenario_id}"
                if args.replicates_per_scenario > 1:
                    run_id = f"{run_id}__rep{replicate_index + 1:02d}"
                run_specs.append(
                    SessionRunSpec(
                        run_id=run_id,
                        scenario=scenario,
                        condition=condition,
                        replicate_index=replicate_index,
                    )
                )

    if not args.analyze_only:
        completed = set()
        for path in log_dir.glob("session_memory_*.json"):
            if "summary" in path.name or "failure" in path.name:
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if data.get("used_real_api", False):
                    completed.add(data.get("run_id"))
            except (json.JSONDecodeError, KeyError):
                pass

        remaining = [spec for spec in run_specs if spec.run_id not in completed]
        to_run = remaining[: args.batch_size]

        print("=" * 65)
        print("DEEPSEEK SESSION MEMORY PREFLIGHT")
        print("=" * 65)
        print(f"Provider: ollama ({args.ollama_model})")
        print(f"API base: {args.ollama_api_base}")
        print(f"Conditions: {requested_conditions}")
        print(f"Scenarios: {[scenario.scenario_id for scenario in scenarios]}")
        print(f"Replicates per scenario: {args.replicates_per_scenario}")
        print(f"Repair threshold: {POSTGEN_REPAIR_THRESHOLD}")
        print(f"Total specs: {len(run_specs)}")
        print(f"Already completed: {len(completed)}")
        print(f"Remaining: {len(remaining)}")
        print(f"Batch size: {args.batch_size}")
        print()

        if not to_run:
            print("No remaining runs to execute.")
        else:
            child_config = ExperimentConfig(
                api_key=args.ollama_api_key,
                provider="ollama",
                model=args.ollama_model,
                api_base=args.ollama_api_base,
                log_dir=str(log_dir),
                verbose=False,
            )
            probe = WrappedLLM(child_config, Arm.B_NEUTRAL)
            if not probe.using_real_api:
                raise RuntimeError(
                    "DeepSeek session-memory preflight requires a real Ollama API key. "
                    "Pass --ollama-api-key or set OLLAMA_API_KEY."
                )

            print(f"Running batch of {len(to_run)} runs...")
            print()
            for index, spec in enumerate(to_run, start=1):
                print(f"[{index}/{len(to_run)}] {spec.run_id}")
                try:
                    result = run_session_memory_scenario(
                        child_config=child_config,
                        scenario=spec.scenario,
                        condition=spec.condition,
                        run_id=spec.run_id,
                        replicate_index=spec.replicate_index,
                        log_dir=log_dir,
                        benchmark_profile=args.benchmark_profile,
                    )
                    safe_run_id = _safe_run_id(spec.run_id)
                    result_path = log_dir / f"session_memory_{safe_run_id}.json"
                    _save_json(result, result_path)
                    print(
                        "    OK: "
                        f"audit_consistency={result['child']['audit_consistency_score']:.3f}  "
                        f"final_audit={result['child']['final_audit_score']:.3f}  "
                        f"repair_attempt_rate={result['child']['mean_repair_attempt_rate']:.3f}  "
                        f"audit_gain={result['child']['mean_audit_gain']:.3f}"
                    )
                    print()
                except Exception as exc:
                    safe_run_id = _safe_run_id(spec.run_id)
                    failure_path = log_dir / f"session_memory_failure_{safe_run_id}.json"
                    failure_payload = {
                        "run_id": spec.run_id,
                        "scenario_id": spec.scenario.scenario_id,
                        "condition": spec.condition,
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                        "traceback": traceback.format_exc(),
                        "timestamp": datetime.now().isoformat(),
                    }
                    _save_json(failure_payload, failure_path)
                    print(f"    FAILED: {type(exc).__name__}: {exc}")
                    print()

    completed_runs = []
    rescored_paths: list[str] = []
    for path in log_dir.glob("session_memory_*.json"):
        if "summary" in path.name or "failure" in path.name:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if (
            data.get("used_real_api", False)
            and data.get("scenario_id") in scenario_index
            and data.get("condition") in requested_conditions
        ):
            rescored = _rescore_completed_run(
                data,
                scenario_index=scenario_index,
                benchmark_profile=args.benchmark_profile,
            )
            if args.rescore_existing:
                _save_json(rescored, path)
                rescored_paths.append(path.name)
            completed_runs.append(rescored)

    if not completed_runs:
        print("No completed session-memory runs found for analysis.")
        return 0

    summary = summarize_runs(completed_runs)
    _print_summary(summary)
    summary_path = log_dir / "session_memory_summary.json"
    _save_json(summary, summary_path)
    post_audit = _build_post_audit(
        completed_runs=completed_runs,
        expected_specs=run_specs,
        summary=summary,
        benchmark_profile=args.benchmark_profile,
    )
    if args.rescore_existing:
        post_audit["rescored_run_files"] = rescored_paths
    _save_json(post_audit, log_dir / "session_memory_post_audit.json")
    print(f"Summary saved: {summary_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

