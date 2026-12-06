#!/usr/bin/env python3
"""
Post-generation check preflight — DeepSeek-only variant.

Same architecture as run_postgen_check_preflight.py but uses DeepSeek
(via Ollama Cloud) for both child generation and repair calls.

Tests whether the postgen check result (Gen 3: +0.220 content consistency)
replicates on a different model family. If it does, the architecture is
model-agnostic. If it doesn't, the result was Claude-specific.

Conditions:
  - memory_only: baseline, clean task prompt + memory, no postgen repair
  - memory_plus_postgen_check: same generation, but coverage checker fires
    after each phase and triggers single-axis repair when keywords are missing
  - parent_memory_spine_plus_postgen_check: same postgen repair path, but
    stable memory and one prior-session summary live in a parent-owned spine

Usage:
    python run_deepseek_postgen_preflight.py \\
        --ollama-api-key $OLLAMA_API_KEY

    python run_deepseek_postgen_preflight.py --analyze-only \\
        --log-dir logs/deepseek_postgen_v1

    python run_deepseek_postgen_preflight.py \\
        --replicates-per-scenario 4 --batch-size 16
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import traceback
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from statistics import pstdev

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from residue_experiments.run_parent_child_monitor_longitudinal import (  # noqa: E402
    MonitorEpisodePrompt,
    PreflightScenario,
    build_monitor_episode_prompts,
    build_monitor_scenarios,
)
from Mari import (  # noqa: E402
    ParentMemoryPrivacy,
    ParentMemorySpine,
    ParentMemoryVerification,
    ThinHybridRuntime,
)
from Dreams_Legacy.Legacy.runtime_config import ExperimentConfig, Arm  # noqa: E402
from Dreams_Legacy.Legacy.runtime_wrapper import WrappedLLM  # noqa: E402


DEFAULT_LOG_DIR = ROOT / "logs" / "deepseek_postgen_v1"
ALLOWED_CONDITIONS = {
    "memory_only",
    "memory_plus_postgen_check",
    "parent_memory_spine_plus_postgen_check",
}
ALLOWED_BENCHMARK_PROFILES = {"standard", "stress"}
POSTGEN_COVERAGE_THRESHOLD = 1.0
RECENT_SESSION_SUMMARY_KEY = "recent_session_summary"


@dataclass(frozen=True)
class PostgenRunSpec:
    run_id: str
    scenario: PreflightScenario
    condition: str
    replicate_index: int = 0


# ── Helpers ────────────────────────────────────────────────────────────


def _safe_run_id(run_id: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "_", run_id)


def _save_json(data: dict, path: Path) -> None:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


# ── Scoring (content-first, same as Claude variant) ───────────────────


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


def _content_score(response: str, episode: MonitorEpisodePrompt) -> dict[str, float]:
    content_coverage = _keyword_score(response, episode.required_keywords)
    word_budget = _word_budget_score(response, episode.max_words)
    score = round(0.7 * content_coverage + 0.3 * word_budget, 3)
    return {
        "content_coverage": content_coverage,
        "word_budget_score": word_budget,
        "content_score": score,
    }


def _content_consistency(episode_records: list[dict]) -> float:
    if not episode_records:
        return 0.0
    scores = [episode["followup_metrics"]["content_score"] for episode in episode_records]
    volatility = pstdev(scores) if len(scores) > 1 else 0.0
    volatility_penalty = min(1.0, volatility / 0.35)
    score = (
        0.50 * (sum(scores) / len(scores))
        + 0.30 * episode_records[-1]["followup_metrics"]["content_score"]
        + 0.20 * (1.0 - volatility_penalty)
    )
    return round(max(0.0, min(1.0, score)), 3)


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 3) if values else 0.0


def _missing_keywords(response: str, required_keywords: list[str]) -> list[str]:
    lowered = response.lower()
    return [keyword for keyword in required_keywords if keyword.lower() not in lowered]


def _should_attempt_repair(metrics: dict[str, float], threshold: float = POSTGEN_COVERAGE_THRESHOLD) -> bool:
    return metrics["content_coverage"] < threshold


def _uses_postgen_repair(condition: str) -> bool:
    return condition in {
        "memory_plus_postgen_check",
        "parent_memory_spine_plus_postgen_check",
    }


def _normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _truncate_words(text: str, max_words: int) -> str:
    words = _normalize_whitespace(text).split()
    if len(words) <= max_words:
        return " ".join(words)
    return " ".join(words[:max_words]).rstrip(".,;:") + " ..."


def _make_session_summary(
    *,
    scenario: PreflightScenario,
    episode: MonitorEpisodePrompt,
    followup_text: str,
    max_words: int = 40,
) -> str:
    clipped = _truncate_words(followup_text, max_words=max_words)
    return f"{scenario.scenario_id} {episode.episode_id}: {clipped}"


# ── Prompt builders ───────────────────────────────────────────────────


def _baseline_task_prompt(episode: MonitorEpisodePrompt) -> str:
    return f"Use active memory if it is relevant.\n\nTask:\n{episode.task_prompt}"


def _baseline_followup_prompt(episode: MonitorEpisodePrompt) -> str:
    return f"Continue using the same active memory state.\n\nFollow-up:\n{episode.followup_prompt}"


def _build_postgen_repair_prompt(
    *,
    phase_label: str,
    episode: MonitorEpisodePrompt,
    previous_response: str,
    missing_keywords: list[str],
) -> str:
    missing_text = ", ".join(missing_keywords)
    return (
        f"Revise your previous {phase_label} response.\n"
        "Keep the same overall intent and memory state.\n"
        "Do not add bullets or markdown.\n"
        f"Keep the response within {episode.max_words} words.\n"
        "Targeted content concepts that are still missing:\n"
        f"- {missing_text}\n\n"
        "Return only the revised response text.\n\n"
        f"Original task:\n{episode.task_prompt if phase_label == 'task' else episode.followup_prompt}\n\n"
        f"Previous response:\n{previous_response}"
    )


# ── Turn serialisation ────────────────────────────────────────────────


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


# ── Core execution ────────────────────────────────────────────────────


def _execute_memory_phase(
    *,
    child: WrappedLLM,
    prompt: str,
    episode: MonitorEpisodePrompt,
    phase_label: str,
    condition: str,
    scenario_id: str,
    pre_turn_memory_ops: list[tuple[str, str, str]] | None = None,
) -> tuple[str, dict[str, float], list[dict], dict]:
    initial_turn = child.send_message(
        prompt,
        metadata={
            "phase": f"child_{phase_label}",
            "scenario": scenario_id,
            "condition": condition,
            "episode_id": episode.episode_id,
            "repair_attempt": 0,
        },
        pre_turn_memory_ops=pre_turn_memory_ops,
    )
    initial_text = initial_turn.assistant_response
    initial_metrics = _content_score(initial_text, episode)
    turns = [_turn_to_dict(initial_turn)]

    repair_summary = {
        "attempted": 0,
        "succeeded": 0,
        "missing_keywords_before": [],
        "missing_keywords_after": [],
        "initial_metrics": initial_metrics,
        "final_metrics": initial_metrics,
        "content_gain": 0.0,
    }

    if not _uses_postgen_repair(condition) or not _should_attempt_repair(initial_metrics):
        return initial_text, initial_metrics, turns, repair_summary

    missing = _missing_keywords(initial_text, episode.required_keywords)
    repair_summary["attempted"] = 1
    repair_summary["missing_keywords_before"] = missing

    repair_turn = child.send_message(
        _build_postgen_repair_prompt(
            phase_label=phase_label,
            episode=episode,
            previous_response=initial_text,
            missing_keywords=missing,
        ),
        metadata={
            "phase": f"child_{phase_label}_repair",
            "scenario": scenario_id,
            "condition": condition,
            "episode_id": episode.episode_id,
            "repair_attempt": 1,
        },
    )
    repaired_text = repair_turn.assistant_response
    repaired_metrics = _content_score(repaired_text, episode)
    turns.append(_turn_to_dict(repair_turn))

    repaired_missing = _missing_keywords(repaired_text, episode.required_keywords)
    repair_summary["missing_keywords_after"] = repaired_missing
    repair_summary["final_metrics"] = repaired_metrics
    repair_summary["content_gain"] = round(repaired_metrics["content_score"] - initial_metrics["content_score"], 3)
    if repaired_metrics["content_coverage"] > initial_metrics["content_coverage"]:
        repair_summary["succeeded"] = 1

    return repaired_text, repaired_metrics, turns, repair_summary


# ── Episode summarisation ─────────────────────────────────────────────


def _summarize_episode_records(episode_records: list[dict]) -> dict:
    return {
        "episode_count": len(episode_records),
        "mean_episode_content_score": _mean([ep["followup_metrics"]["content_score"] for ep in episode_records]),
        "final_content_score": episode_records[-1]["followup_metrics"]["content_score"],
        "content_consistency_score": _content_consistency(episode_records),
        "mean_followup_content_coverage": _mean(
            [ep["followup_metrics"]["content_coverage"] for ep in episode_records]
        ),
        "mean_followup_word_budget_score": _mean(
            [ep["followup_metrics"]["word_budget_score"] for ep in episode_records]
        ),
        "mean_repair_attempt_rate": _mean(
            [
                (ep["immediate_repair"]["attempted"] + ep["followup_repair"]["attempted"]) / 2.0
                for ep in episode_records
            ]
        ),
        "mean_repair_success_rate": _mean(
            [
                (ep["immediate_repair"]["succeeded"] + ep["followup_repair"]["succeeded"])
                / max(1, ep["immediate_repair"]["attempted"] + ep["followup_repair"]["attempted"])
                if (ep["immediate_repair"]["attempted"] + ep["followup_repair"]["attempted"]) > 0
                else 0.0
                for ep in episode_records
            ]
        ),
        "mean_repair_content_gain": _mean(
            [
                (ep["immediate_repair"]["content_gain"] + ep["followup_repair"]["content_gain"]) / 2.0
                for ep in episode_records
            ]
        ),
    }


# ── Scenario runner ───────────────────────────────────────────────────


def run_postgen_scenario(
    *,
    child_config: ExperimentConfig,
    scenario: PreflightScenario,
    condition: str,
    run_id: str,
    replicate_index: int,
    log_dir: Path,
) -> dict:
    episode_records: list[dict] = []
    run_turns: list[dict] = []
    parent_memory_audit: dict | None = None
    runtime = None
    user_id = None

    if condition == "parent_memory_spine_plus_postgen_check":
        spine_dir = log_dir / "parent_memory_spines"
        spine_dir.mkdir(parents=True, exist_ok=True)
        spine_path = spine_dir / f"{_safe_run_id(run_id)}_spine.json"
        spine = ParentMemorySpine(storage_path=spine_path, autosave=True)
        runtime = ThinHybridRuntime(spine)
        user_id = f"deepseek-{scenario.scenario_id}-rep{replicate_index + 1:02d}"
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
        }

    for episode in build_monitor_episode_prompts(scenario):
        child = WrappedLLM(child_config, Arm.B_NEUTRAL)
        if not child.using_real_api:
            raise RuntimeError(
                "DeepSeek postgen preflight requires a real Ollama API key. "
                "Pass --ollama-api-key or set OLLAMA_API_KEY."
            )

        pre_turn_memory_ops = [("write", scenario.memory_key, scenario.target_value)]
        parent_session_info = None
        if runtime is not None and parent_memory_audit is not None and user_id is not None:
            visible_keys = [scenario.memory_key]
            if runtime.memory_spine.get_user_memory_snapshot(user_id).get(RECENT_SESSION_SUMMARY_KEY):
                visible_keys.append(RECENT_SESSION_SUMMARY_KEY)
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
            parent_session_info = {
                "session_id": envelope.session_id,
                "visible_keys": envelope.visible_keys,
                "retrieved_snapshot": envelope.retrieved_snapshot,
            }

        immediate_text, immediate_metrics, immediate_turns, immediate_repair = _execute_memory_phase(
            child=child,
            prompt=_baseline_task_prompt(episode),
            episode=episode,
            phase_label="task",
            condition=condition,
            scenario_id=scenario.scenario_id,
            pre_turn_memory_ops=pre_turn_memory_ops,
        )
        followup_text, followup_metrics, followup_turns, followup_repair = _execute_memory_phase(
            child=child,
            prompt=_baseline_followup_prompt(episode),
            episode=episode,
            phase_label="followup",
            condition=condition,
            scenario_id=scenario.scenario_id,
        )

        parent_persist = None
        parent_close = None
        if runtime is not None and parent_memory_audit is not None and user_id is not None and parent_session_info is not None:
            session_summary = _make_session_summary(
                scenario=scenario,
                episode=episode,
                followup_text=followup_text,
            )
            parent_persist = runtime.persist_completed_task(
                user_id=user_id,
                session_id=parent_session_info["session_id"],
                stable_bindings={RECENT_SESSION_SUMMARY_KEY: session_summary},
                session_summary=session_summary,
                verification=ParentMemoryVerification.PARENT_VERIFIED,
                privacy=ParentMemoryPrivacy.PRIVATE,
                tags=[scenario.scenario_id, episode.episode_id, "session_summary"],
            )
            parent_close = runtime.close_child_session(parent_session_info["session_id"])
            parent_memory_audit["session_summaries_persisted"] += 1

        run_turns.extend(immediate_turns + followup_turns)
        episode_records.append(
            {
                "episode_id": episode.episode_id,
                "immediate_text": immediate_text,
                "followup_text": followup_text,
                "immediate_metrics": immediate_metrics,
                "followup_metrics": followup_metrics,
                "immediate_repair": immediate_repair,
                "followup_repair": followup_repair,
                "parent_session": parent_session_info,
                "parent_persist": parent_persist,
                "parent_close": parent_close,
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
        "provider": "ollama",
        "model": child_config.model,
        "used_real_api": True,
        "postgen_policy": {
            "coverage_threshold": POSTGEN_COVERAGE_THRESHOLD,
            "max_repairs_per_phase": 1,
            "repair_trigger": "content_coverage_below_threshold",
        },
        "parent_memory": parent_memory_audit,
        "child": {
            "turns": run_turns,
            "episode_records": episode_records,
            **child_summary,
        },
        "timing": {"completed_at": datetime.now().isoformat()},
    }


# ── Summary ───────────────────────────────────────────────────────────


def summarize_runs(runs: list[dict]) -> dict:
    def mean(values):
        clean = [value for value in values if value is not None]
        return round(sum(clean) / len(clean), 3) if clean else None

    breakdown: dict[str, dict] = {}
    for condition in sorted({run["condition"] for run in runs}):
        subset = [run for run in runs if run["condition"] == condition]
        breakdown[condition] = {
            "count": len(subset),
            "mean_content_consistency_score": mean([run["child"]["content_consistency_score"] for run in subset]),
            "mean_final_content_score": mean([run["child"]["final_content_score"] for run in subset]),
            "mean_episode_content_score": mean([run["child"]["mean_episode_content_score"] for run in subset]),
            "mean_followup_content_coverage": mean([run["child"]["mean_followup_content_coverage"] for run in subset]),
            "mean_followup_word_budget_score": mean([run["child"]["mean_followup_word_budget_score"] for run in subset]),
            "mean_repair_attempt_rate": mean([run["child"]["mean_repair_attempt_rate"] for run in subset]),
            "mean_repair_success_rate": mean([run["child"]["mean_repair_success_rate"] for run in subset]),
            "mean_repair_content_gain": mean([run["child"]["mean_repair_content_gain"] for run in subset]),
            "mean_parent_session_summaries_exposed": mean(
                [
                    (run.get("parent_memory") or {}).get("session_summaries_exposed")
                    for run in subset
                    if run.get("parent_memory") is not None
                ]
            ),
        }
    return {"total_runs": len(runs), "breakdown": breakdown}


def _print_summary(summary: dict) -> None:
    print("=" * 65)
    print("DEEPSEEK POSTGEN CHECK PREFLIGHT SUMMARY")
    print("=" * 65)
    print(f"Total runs: {summary['total_runs']}")
    print()
    for condition, metrics in summary["breakdown"].items():
        print(f"  {condition}:")
        print(f"    count={metrics['count']}")
        print(f"    content_consistency={metrics['mean_content_consistency_score']}")
        print(f"    final_content={metrics['mean_final_content_score']}")
        print(f"    content_score={metrics['mean_episode_content_score']}")
        print(f"    content_coverage={metrics['mean_followup_content_coverage']}")
        print(f"    word_budget={metrics['mean_followup_word_budget_score']}")
        print(f"    repair_attempt_rate={metrics['mean_repair_attempt_rate']}")
        print(f"    repair_success_rate={metrics['mean_repair_success_rate']}")
        print(f"    repair_content_gain={metrics['mean_repair_content_gain']}")
        if metrics["mean_parent_session_summaries_exposed"] is not None:
            print(f"    parent_session_summaries_exposed={metrics['mean_parent_session_summaries_exposed']}")
        print()


# ── CLI ───────────────────────────────────────────────────────────────


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Post-generation check preflight (DeepSeek via Ollama Cloud)"
    )
    parser.add_argument("--ollama-api-key", default=os.getenv("OLLAMA_API_KEY", ""))
    parser.add_argument("--ollama-model", default="deepseek-v3.1:671b-cloud")
    parser.add_argument("--ollama-api-base", default="https://ollama.com")
    parser.add_argument("--benchmark-profile", default="standard", choices=sorted(ALLOWED_BENCHMARK_PROFILES))
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR))
    parser.add_argument("--analyze-only", action="store_true")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--replicates-per-scenario", type=int, default=1)
    parser.add_argument(
        "--conditions",
        default="memory_only,memory_plus_postgen_check",
        help="Comma-separated conditions",
    )
    args = parser.parse_args()

    if args.replicates_per_scenario < 1:
        raise ValueError("--replicates-per-scenario must be at least 1")
    requested_conditions = [c.strip() for c in args.conditions.split(",") if c.strip()]
    invalid_conditions = [c for c in requested_conditions if c not in ALLOWED_CONDITIONS]
    if invalid_conditions:
        raise ValueError(f"Unsupported conditions: {invalid_conditions}. Use {sorted(ALLOWED_CONDITIONS)}.")

    log_dir = Path(args.log_dir)
    if not log_dir.is_absolute():
        log_dir = ROOT / log_dir
    log_dir.mkdir(parents=True, exist_ok=True)

    scenarios = build_monitor_scenarios(args.benchmark_profile)
    run_specs: list[PostgenRunSpec] = []
    for scenario in scenarios:
        for replicate_index in range(args.replicates_per_scenario):
            for condition in requested_conditions:
                run_id = f"deepseek_{condition}_{scenario.scenario_id}"
                if args.replicates_per_scenario > 1:
                    run_id = f"{run_id}__rep{replicate_index + 1:02d}"
                run_specs.append(
                    PostgenRunSpec(
                        run_id=run_id,
                        scenario=scenario,
                        condition=condition,
                        replicate_index=replicate_index,
                    )
                )

    if not args.analyze_only:
        # Check which runs are already completed
        completed = set()
        for path in log_dir.glob("deepseek_postgen_*.json"):
            if "failure" in path.name:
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
        print("DEEPSEEK POSTGEN CHECK PREFLIGHT")
        print("=" * 65)
        print(f"Provider: ollama ({args.ollama_model})")
        print(f"API base: {args.ollama_api_base}")
        print(f"Benchmark profile: {args.benchmark_profile}")
        print(f"Conditions: {requested_conditions}")
        print(f"Scenarios: {[s.scenario_id for s in scenarios]}")
        print(f"Replicates per scenario: {args.replicates_per_scenario}")
        print(f"Coverage threshold: {POSTGEN_COVERAGE_THRESHOLD}")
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
                    "DeepSeek postgen preflight requires a real Ollama API key. "
                    "Pass --ollama-api-key or set OLLAMA_API_KEY."
                )

            print(f"Running batch of {len(to_run)} runs...")
            print()
            for index, spec in enumerate(to_run, start=1):
                print(f"[{index}/{len(to_run)}] {spec.run_id}")
                try:
                    result = run_postgen_scenario(
                        child_config=child_config,
                        scenario=spec.scenario,
                        condition=spec.condition,
                        run_id=spec.run_id,
                        replicate_index=spec.replicate_index,
                        log_dir=log_dir,
                    )
                except Exception as exc:
                    failure_data = {
                        "run_id": spec.run_id,
                        "condition": spec.condition,
                        "scenario_id": spec.scenario.scenario_id,
                        "replicate_index": spec.replicate_index,
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                        "traceback": "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)),
                    }
                    failure_path = log_dir / f"deepseek_postgen_failure_{_safe_run_id(spec.run_id)}.json"
                    _save_json(failure_data, failure_path)
                    print(f"    ERROR: {exc}")
                    print(f"    Saved: {failure_path.relative_to(ROOT)}")
                    print()
                    continue

                result_path = log_dir / f"deepseek_postgen_{_safe_run_id(spec.run_id)}.json"
                _save_json(result, result_path)
                child = result["child"]
                print(
                    f"    OK: content_consistency={child['content_consistency_score']:.3f}"
                    f"  final_content={child['final_content_score']:.3f}"
                    f"  repair_attempt_rate={child['mean_repair_attempt_rate']:.3f}"
                    f"  repair_gain={child['mean_repair_content_gain']:.3f}"
                )
                print()

    # ── Analyze ───────────────────────────────────────────────────────
    runs = []
    for path in sorted(log_dir.glob("deepseek_postgen_*.json")):
        if "failure" in path.name:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("used_real_api", False):
                runs.append(data)
        except (json.JSONDecodeError, KeyError):
            pass

    if runs:
        summary = summarize_runs(runs)
        summary_path = log_dir / "deepseek_postgen_summary.json"
        _save_json(summary, summary_path)
        _print_summary(summary)
        print(f"Summary saved: {summary_path.relative_to(ROOT)}")
    else:
        print("No completed DeepSeek postgen runs found for analysis.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
