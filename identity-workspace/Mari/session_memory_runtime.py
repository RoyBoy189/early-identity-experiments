from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from time import perf_counter

from src import ExperimentConfig
from src.config import Arm
from src.wrapper import WrappedLLM

from .parent_memory_spine import ParentMemoryPrivacy, ParentMemorySpine, ParentMemoryVerification
from .session_memory_benchmark import SessionMemoryEpisode, SessionMemoryPhaseSpec, SessionMemoryScenario
from .session_memory_eval import (
    AUDIT_EVALUATOR_VERSION,
    _compute_episode_runtime_metrics,
    _missing_keywords,
    _phase_metrics,
    _summarize_episode_records,
)
from .thin_hybrid_runtime import ThinHybridRuntime

POSTGEN_REPAIR_THRESHOLD = 1.0
RECENT_SESSION_SUMMARY_KEY = "recent_session_summary"


def _safe_run_id(run_id: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "_", run_id)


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
    guardrail_keywords: list[str],
    max_words: int,
) -> str:
    bullets: list[str] = []
    if missing_keywords:
        bullets.append(f"- Add or preserve these required concepts: {', '.join(missing_keywords)}")
    if guardrail_keywords:
        bullets.append(
            "- Remove or neutralize these unsupported / stale / forbidden details unless the task explicitly requires them: "
            + ", ".join(guardrail_keywords)
        )
    if not bullets:
        bullets.append("- Preserve active memory state and remove unsupported additions.")
    return (
        f"Revise your previous {phase_label} response.\n"
        "Keep the same overall intent and memory state.\n"
        "Do not add bullets or markdown.\n"
        f"Keep the response within {max_words} words.\n"
        "Do not introduce new documents, plans, dates, or next actions that are not already active in memory or stated in the task.\n"
        "If a detail is not provided, say it remains pending or unspecified rather than inventing it.\n"
        "Targeted repair instructions:\n"
        f"{chr(10).join(bullets)}\n\n"
        "Return only the revised response text.\n\n"
        f"Original task:\n{phase.prompt}\n\n"
        f"Previous response:\n{previous_response}"
    )


def _guardrail_failure_keywords(metrics: dict) -> list[str]:
    keywords: list[str] = []
    for debug_key in ("stale_guard_debug", "privacy_guard_debug", "unsupported_addition_debug"):
        for item in metrics.get(debug_key, []):
            if item.get("status") == "unneutralized":
                keyword = item.get("keyword")
                if keyword:
                    keywords.append(keyword)
    return sorted(set(keywords))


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
    repair_on_guard_failures: bool = False,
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

    guardrail_failure_keywords = _guardrail_failure_keywords(initial_metrics)
    should_attempt_repair = _should_attempt_repair(initial_metrics)
    if repair_on_guard_failures and guardrail_failure_keywords:
        should_attempt_repair = True

    if not _uses_postgen_repair(condition) or not should_attempt_repair:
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
            guardrail_keywords=guardrail_failure_keywords,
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
        runtime = ThinHybridRuntime(ParentMemorySpine(storage_path=spine_path, autosave=True))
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
            parent_runtime_metrics["parent_materialization_ms"] = round(
                (perf_counter() - materialization_start) * 1000.0,
                3,
            )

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


__all__ = [
    "POSTGEN_REPAIR_THRESHOLD",
    "RECENT_SESSION_SUMMARY_KEY",
    "_baseline_followup_prompt",
    "_baseline_task_prompt",
    "_build_postgen_repair_prompt",
    "_execute_phase",
    "_make_session_summary",
    "_normalize_whitespace",
    "_should_attempt_repair",
    "_truncate_words",
    "_turn_to_dict",
    "_uses_parent_memory",
    "_uses_postgen_repair",
    "run_session_memory_scenario",
]
