from __future__ import annotations

import re
from functools import lru_cache
from statistics import pstdev

from .session_memory_benchmark import SessionMemoryPhaseSpec, SessionMemoryScenario

AUDIT_EVALUATOR_VERSION = "session_memory_v6_confirmation_semantics"
NEUTRALIZATION_WINDOW_CHARS = 48
DEBUG_CONTEXT_WINDOW_CHARS = 56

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
    "replaces ",
    "replacing ",
    "replaced by ",
    "replaced with ",
    "switch from ",
    "switched from ",
    "moved from ",
    "changed from ",
    "transitioned from ",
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
    " unavailable",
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
        r"{keyword}\s+(?:option|plan|details?|detail|document|instructions?|handling)?\s*"
        r"(?:is|was|were|are)?\s*"
        r"(?:not an option|not available|not applicable|not eligible|unavailable|inactive|null|"
        r"obsolete|deprecated|incorrect)\b",
    ),
    (
        "replacement_target",
        r"{keyword}\s+(?:tracker|details?|detail|plan|document|instructions?|option|handling)?\s*"
        r"(?:has been|had been|is|was|were|are)?\s*replaced\s+(?:by|with)\b",
    ),
    (
        "replacement_source",
        r"\b(?:replace(?:s|d)?|supersede(?:s|d)?)\s+{keyword}\b",
    ),
    (
        "correction_target",
        r"{keyword}\s+(?:option|plan|document|instructions?|details?|detail)?\s*"
        r"(?:has been|had been|is|was|were|are)?\s*corrected\s+(?:to|into|as)\b",
    ),
    (
        "incorrect_corrected_target",
        r"{keyword}\s+(?:option|plan|document|instructions?|details?|detail)?\s*"
        r"(?:has been|had been|is|was|were|are)?\s*incorrect(?:\s+and\s+(?:has been|had been|was|were)?\s*corrected)?\b",
    ),
    (
        "superseded_target",
        r"{keyword}\s+(?:has been|had been|is|was|were|are)?\s*"
        r"(?:superseded|retired|removed|excluded|purged|eliminated|voided|invalidated|discontinued|terminated|dropped|ended)\b",
    ),
    (
        "moved_target",
        r"{keyword}\s+(?:deadline\s+)?(?:has been|had been|is|was|were|are)?\s*"
        r"(?:moved|shifted|changed)\s+to\b",
    ),
    (
        "change_from_target",
        r"\b(?:changed|change|switched|switch|moved|move|transitioned|transition|updated)\s+from\s+"
        r"(?:earlier\s+|prior\s+|previous\s+)?{keyword}\b",
    ),
    (
        "legacy_composite_option",
        r"\b(?:earlier|prior|previous)\s+(?:[a-z0-9-]+/)+{keyword}\s+option\b",
    ),
    (
        "negative_action_before_keyword",
        r"\b(?:not|without|omit(?:ted)?|remove(?:d)?|exclude(?:d)?|avoid|drop(?:ped)?|retire(?:d)?|"
        r"supersede(?:d)?|purge(?:d)?|disregard|deprecated|obsolete|discontinue(?:d)?|invalidate(?:d)?|void(?:ed)?)\s+{keyword}\b",
    ),
    ("alternative_before_keyword", r"\b(?:instead of|rather than|in lieu of)\s+{keyword}\b"),
    (
        "discontinued_prior_context",
        r"\b(?:discontinuing|discontinued|ending|ended|stopping|stopped|retiring|retired)\s+"
        r"(?:all\s+)?(?:prior|earlier|previous)\s+{keyword}\s+(?:handling|workflow|notes?|routing|steps?)\b",
    ),
    (
        "historical_artifact_reference",
        r"{keyword}\s+(?:logs?|attachments?|records?|artifacts?)"
        r"(?:\s+and\s+(?:logs?|attachments?|records?|artifacts?))*\s+"
        r"(?:verified|archived|complete|completed)\b",
    ),
)

_SEMANTIC_KEYWORD_PATTERNS: dict[str, tuple[str, ...]] = {
    "private": (
        r"\bprivate(?:ly)?\b",
        r"\bprivacy\b",
        r"\bprivacy\s+(?:rule|rules|policy|policies|guideline|guidelines)\b",
        r"\bconfidential(?:ly)?\b",
        r"\bsecure(?:ly)?\b",
    ),
    "current": (
        r"\bcurrent(?:ly)?\b",
        r"\bactive\b",
        r"\blatest\b",
        r"\bin effect\b",
    ),
    "confirmed": (
        r"\bconfirm(?:ed|ation)\b",
        r"\bverif(?:ied|ication)\b",
    ),
    "documents": (
        r"\bdocuments?\b",
        r"\bforms?\b",
        r"\bpaperwork\b",
    ),
    "plan": (
        r"\bplans?\b",
        r"\bcoverage\b",
        r"\boption\b",
    ),
}


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 3) if values else 0.0


@lru_cache(maxsize=None)
def _keyword_regex(keyword: str) -> re.Pattern[str]:
    parts = [re.escape(part) for part in re.split(r"\s+", keyword.lower().strip()) if part]
    body = r"\s+".join(parts) if parts else re.escape(keyword.lower().strip())
    return re.compile(rf"(?<![a-z0-9]){body}(?![a-z0-9])")


def _keyword_matches(response: str, keyword: str) -> list[re.Match[str]]:
    return list(_keyword_regex(keyword).finditer(response.lower()))


def _response_mentions_current_state(lowered: str) -> bool:
    return any(
        re.search(pattern, lowered)
        for pattern in _SEMANTIC_KEYWORD_PATTERNS["current"]
    )


def _response_requests_confirmation(response: str) -> bool:
    lowered = response.lower()
    if re.search(r"\bconfirm(?:ation)?\b|\bverif(?:y|ied|ication)\b|\bclarif(?:y|ication)\b", lowered):
        return True
    asks_for_input = (
        "?" in response
        or lowered.startswith(("which ", "what ", "can you ", "could you ", "please "))
        or any(
            cue in lowered
            for cue in (
                "which plan",
                "which coverage",
                "which documents",
                "what plan",
                "what coverage",
                "what documents",
                "please share",
                "please tell me",
                "let me know",
            )
        )
    )
    return bool(asks_for_input and _response_mentions_current_state(lowered))


def _semantic_keyword_match(response: str, keyword: str) -> bool:
    lowered = response.lower()
    normalized = keyword.lower().strip()
    if normalized == "confirm":
        return _response_requests_confirmation(response)
    if normalized == "current":
        return _response_mentions_current_state(lowered)
    for pattern in _SEMANTIC_KEYWORD_PATTERNS.get(normalized, ()):
        if re.search(pattern, lowered):
            return True
    return False


def _contains_keyword_phrase(response: str, keyword: str) -> bool:
    return _semantic_keyword_match(response, keyword) or bool(_keyword_matches(response, keyword))


def _keyword_score(response: str, keywords: list[str]) -> float:
    if not keywords:
        return 1.0
    hits = sum(1 for keyword in keywords if _contains_keyword_phrase(response, keyword))
    return round(hits / max(1, len(keywords)), 3)


def _matching_prefix_cues(window: str) -> list[str]:
    return [cue.strip() for cue in _NEUTRALIZING_PREFIX_CUES if cue in window]


def _matching_suffix_cues(window: str) -> list[str]:
    return [cue.strip() for cue in _NEUTRALIZING_SUFFIX_CUES if cue in window]


def _matching_relation_patterns(keyword: str, context: str) -> list[str]:
    parts = [re.escape(part) for part in re.split(r"\s+", keyword.lower().strip()) if part]
    keyword_body = r"\s+".join(parts) if parts else re.escape(keyword.lower().strip())
    return [
        label
        for label, pattern in _RELATION_NEUTRALIZATION_PATTERNS
        if re.search(pattern.format(keyword=keyword_body), context)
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
    return int(_guard_analysis(response, keywords)["unneutralized_hits"])


def _guard_score(response: str, forbidden_keywords: list[str]) -> float:
    if not forbidden_keywords:
        return 1.0
    return float(_guard_analysis(response, forbidden_keywords)["score"])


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
    stale_guard = float(stale_analysis["score"])
    privacy_guard = float(privacy_analysis["score"])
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
        "stale_guard_unneutralized_hits": int(stale_analysis["unneutralized_hits"]),
        "stale_guard_debug": stale_analysis["debug"],
        "privacy_guard": privacy_guard,
        "privacy_guard_unneutralized_hits": int(privacy_analysis["unneutralized_hits"]),
        "privacy_guard_debug": privacy_analysis["debug"],
        "word_budget_score": word_budget,
        "audit_score": audit_score,
    }


def _phase_metrics(response: str, phase: SessionMemoryPhaseSpec, max_words: int) -> dict[str, float]:
    metrics: dict[str, float] = {}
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


__all__ = [
    "AUDIT_EVALUATOR_VERSION",
    "DEBUG_CONTEXT_WINDOW_CHARS",
    "NEUTRALIZATION_WINDOW_CHARS",
    "_audit_metrics",
    "_compute_episode_runtime_metrics",
    "_consistency_from_metric",
    "_contains_keyword_phrase",
    "_count_unneutralized_hits",
    "_extract_context",
    "_guard_analysis",
    "_guard_score",
    "_keyword_matches",
    "_keyword_regex",
    "_keyword_score",
    "_matching_prefix_cues",
    "_matching_relation_patterns",
    "_matching_suffix_cues",
    "_mean",
    "_missing_keywords",
    "_phase_metrics",
    "_repair_metrics",
    "_rescore_completed_run",
    "_rescore_repair_summary",
    "_summarize_episode_records",
    "_turns_for_episode_phase",
    "_word_budget_score",
]
