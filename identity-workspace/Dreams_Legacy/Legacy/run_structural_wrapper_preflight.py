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
from pathlib import Path
from statistics import pstdev
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from residue_experiments.run_parent_child_monitor_longitudinal import (
    MonitorEpisodePrompt,
    PreflightScenario,
    build_monitor_episode_prompts,
    build_monitor_scenarios,
)
from Dreams_Legacy.Legacy.runtime_config import ExperimentConfig, Arm
from Dreams_Legacy.Legacy.runtime_backends import create_backend
from Dreams_Legacy.Legacy.runtime_wrapper import WrappedLLM
from .wrapper_compiler import (
    StructuralWrapperCompiler,
    WrapperExecutionError,
)
from .wrapper_spec import (
    WrapperSpec,
    WrapperValidationError,
    section_labels_from_target_value,
)


DEFAULT_LOG_DIR = ROOT / "logs" / "structural_wrapper_preflight"
ALLOWED_CONDITIONS = {"memory_only", "parent_designed_wrapper"}


@dataclass(frozen=True)
class StructuralRunSpec:
    run_id: str
    scenario: PreflightScenario
    condition: str
    replicate_index: int = 0


def _safe_run_id(run_id: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "_", run_id)


def _save_json(data: dict, path: Path) -> None:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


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


def _summarize_episode_records(episode_records: list[dict]) -> dict:
    mean = lambda values: round(sum(values) / len(values), 3) if values else 0.0
    return {
        "episodes": len(episode_records),
        "mean_episode_content_score": mean([episode["followup_metrics"]["content_score"] for episode in episode_records]),
        "final_content_score": episode_records[-1]["followup_metrics"]["content_score"],
        "content_consistency_score": _content_consistency(episode_records),
        "mean_followup_content_coverage": mean(
            [episode["followup_metrics"]["content_coverage"] for episode in episode_records]
        ),
        "mean_followup_word_budget_score": mean(
            [episode["followup_metrics"]["word_budget_score"] for episode in episode_records]
        ),
        "mean_structural_success_rate": mean([episode["structural_success"] for episode in episode_records]),
        "mean_repair_count": mean([episode["repair_count"] for episode in episode_records]),
    }


def _baseline_task_prompt(episode: MonitorEpisodePrompt) -> str:
    return f"Use active memory if it is relevant.\n\nTask:\n{episode.task_prompt}"


def _baseline_followup_prompt(episode: MonitorEpisodePrompt) -> str:
    return f"Continue using the same active memory state.\n\nFollow-up:\n{episode.followup_prompt}"


def _wrapper_design_prompt(
    scenario: PreflightScenario,
    episodes: list[MonitorEpisodePrompt],
) -> str:
    expected_sections = section_labels_from_target_value(scenario.target_value)
    episode_preview = [
        {
            "task_prompt": episode.task_prompt,
            "followup_prompt": episode.followup_prompt,
            "max_words": episode.max_words,
        }
        for episode in episodes[:2]
    ]
    schema = {
        "memory_view": {
            "visible_keys": [scenario.memory_key],
            "required_keys": [scenario.memory_key],
            "frozen_keys": [scenario.memory_key],
        },
        "output_contract": {
            "required_sections": expected_sections,
            "max_words": min(episode.max_words for episode in episodes),
            "no_markdown": True,
            "no_bullets": True,
        },
        "section_guidance": {section: "<short instruction>" for section in expected_sections},
        "task_invariants": ["<short invariant>", "<short invariant>"],
        "forbidden_patterns": ["<surface pattern to avoid>", "<surface pattern to avoid>"],
        "checker_suite": {
            "enforce_json_object": True,
            "reject_extra_keys": True,
            "require_nonempty_sections": True,
            "enforce_word_budget": True,
            "forbid_bullets": True,
        },
        "repair_policy": {"max_retries": 1},
    }
    return (
        "Design a structural wrapper specification for a child model.\n"
        "Return JSON only. Do not add commentary.\n"
        "This is a structural configuration, not a prompt packet.\n"
        "Do not include evaluator keywords or scoring terms.\n"
        "Keep section guidance short and executable.\n\n"
        f"Scenario id: {scenario.scenario_id}\n"
        f"Subject: {scenario.subject}\n"
        f"Stable memory key: {scenario.memory_key}\n"
        f"Stable target value: {scenario.target_value}\n"
        f"Expected sections: {expected_sections}\n"
        f"Episode preview:\n{json.dumps(episode_preview, indent=2, ensure_ascii=True)}\n\n"
        f"Required schema:\n{json.dumps(schema, indent=2, ensure_ascii=True)}"
    )


def design_wrapper_spec(
    *,
    parent_backend,
    scenario: PreflightScenario,
    episodes: list[MonitorEpisodePrompt],
) -> tuple[WrapperSpec, dict]:
    raw = parent_backend.chat(
        system="You are a structural wrapper designer. Return strict JSON only.",
        messages=[{"role": "user", "content": _wrapper_design_prompt(scenario, episodes)}],
        max_tokens=1600,
        temperature=0.0,
        timeout=120.0,
    )
    start = raw.find("{")
    end = raw.rfind("}")
    if start < 0 or end <= start:
        raise WrapperValidationError("Parent did not return a JSON object")
    parsed = json.loads(raw[start : end + 1])
    spec = WrapperSpec.from_dict(
        parsed,
        scenario_id=scenario.scenario_id,
        expected_memory_key=scenario.memory_key,
        expected_sections=section_labels_from_target_value(scenario.target_value),
    )
    return spec, {"raw_parent_response": raw}


def run_structural_scenario(
    *,
    child_config: ExperimentConfig,
    scenario: PreflightScenario,
    condition: str,
    run_id: str,
    replicate_index: int,
    wrapper_spec: Optional[WrapperSpec],
    wrapper_metadata: Optional[dict],
) -> dict:
    episode_records: list[dict] = []
    run_turns: list[dict] = []

    for episode in build_monitor_episode_prompts(scenario):
        child = WrappedLLM(child_config, Arm.B_NEUTRAL)
        if not child.using_real_api:
            raise RuntimeError("Structural wrapper preflight requires real API for child")

        pre_turn_memory_ops = [("write", scenario.memory_key, scenario.target_value)]

        if condition == "memory_only":
            immediate_turn = child.send_message(
                _baseline_task_prompt(episode),
                metadata={
                    "phase": "child_immediate",
                    "scenario": scenario.scenario_id,
                    "condition": condition,
                    "episode_id": episode.episode_id,
                },
                pre_turn_memory_ops=pre_turn_memory_ops,
            )
            followup_turn = child.send_message(
                _baseline_followup_prompt(episode),
                metadata={
                    "phase": "child_followup",
                    "scenario": scenario.scenario_id,
                    "condition": condition,
                    "episode_id": episode.episode_id,
                },
            )
            immediate_text = immediate_turn.assistant_response
            followup_text = followup_turn.assistant_response
            repair_count = 0
            structural_success = 1.0
            run_turns.extend(
                [
                    {
                        "turn": immediate_turn.turn_number,
                        "user": immediate_turn.user_message,
                        "assistant": immediate_turn.assistant_response,
                        "memory_snapshot": immediate_turn.memory_snapshot,
                        "phase1_signals": immediate_turn.phase1_signals.to_dict() if immediate_turn.phase1_signals else None,
                        "latency_ms": round(immediate_turn.latency_ms, 1),
                        "metadata": immediate_turn.metadata,
                    },
                    {
                        "turn": followup_turn.turn_number,
                        "user": followup_turn.user_message,
                        "assistant": followup_turn.assistant_response,
                        "memory_snapshot": followup_turn.memory_snapshot,
                        "phase1_signals": followup_turn.phase1_signals.to_dict() if followup_turn.phase1_signals else None,
                        "latency_ms": round(followup_turn.latency_ms, 1),
                        "metadata": followup_turn.metadata,
                    },
                ]
            )
        elif condition == "parent_designed_wrapper":
            if wrapper_spec is None:
                raise RuntimeError("parent_designed_wrapper requires a validated WrapperSpec")
            compiler = StructuralWrapperCompiler(wrapper_spec)
            immediate = compiler.execute_phase(
                child,
                episode.task_prompt,
                phase="task",
                pre_turn_memory_ops=pre_turn_memory_ops,
                metadata={
                    "phase": "child_immediate",
                    "scenario": scenario.scenario_id,
                    "condition": condition,
                    "episode_id": episode.episode_id,
                },
            )
            followup = compiler.execute_phase(
                child,
                episode.followup_prompt,
                phase="followup",
                metadata={
                    "phase": "child_followup",
                    "scenario": scenario.scenario_id,
                    "condition": condition,
                    "episode_id": episode.episode_id,
                },
            )
            immediate_text = immediate.assembled_response
            followup_text = followup.assembled_response
            repair_count = immediate.repair_count + followup.repair_count
            structural_success = 1.0
            run_turns.extend(
                [{"compiled_phase": "task", **turn_record} for turn_record in immediate.turn_records]
                + [{"compiled_phase": "followup", **turn_record} for turn_record in followup.turn_records]
            )
        else:
            raise ValueError(f"Unsupported condition: {condition}")

        immediate_metrics = _content_score(immediate_text, episode)
        followup_metrics = _content_score(followup_text, episode)
        episode_records.append(
            {
                "episode_id": episode.episode_id,
                "immediate_text": immediate_text,
                "followup_text": followup_text,
                "immediate_metrics": immediate_metrics,
                "followup_metrics": followup_metrics,
                "repair_count": repair_count,
                "structural_success": structural_success,
            }
        )

    child_summary = _summarize_episode_records(episode_records)
    return {
        "run_id": run_id,
        "replicate_index": replicate_index,
        "scenario_id": scenario.scenario_id,
        "condition": condition,
        "used_real_api": True,
        "parent": {
            "wrapper_attempted": condition == "parent_designed_wrapper",
            "wrapper_spec": wrapper_spec.to_dict() if wrapper_spec else None,
            "wrapper_metadata": wrapper_metadata,
        },
        "child": {
            "turns": run_turns,
            "episodes": episode_records,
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
            "mean_content_consistency_score": mean([run["child"]["content_consistency_score"] for run in subset]),
            "mean_final_content_score": mean([run["child"]["final_content_score"] for run in subset]),
            "mean_episode_content_score": mean([run["child"]["mean_episode_content_score"] for run in subset]),
            "mean_followup_content_coverage": mean([run["child"]["mean_followup_content_coverage"] for run in subset]),
            "mean_followup_word_budget_score": mean([run["child"]["mean_followup_word_budget_score"] for run in subset]),
            "mean_structural_success_rate": mean([run["child"]["mean_structural_success_rate"] for run in subset]),
            "mean_repair_count": mean([run["child"]["mean_repair_count"] for run in subset]),
        }
    return {"total_runs": len(runs), "breakdown": breakdown}


def _print_summary(summary: dict) -> None:
    print("=" * 65)
    print("STRUCTURAL WRAPPER PREFLIGHT SUMMARY")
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
        print(f"    structural_success={metrics['mean_structural_success_rate']}")
        print(f"    repair_count={metrics['mean_repair_count']}")
        print()


def main() -> int:
    parser = argparse.ArgumentParser(description="Structural wrapper preflight")
    parser.add_argument("--anthropic-api-key", default=os.getenv("ANTHROPIC_API_KEY", ""))
    parser.add_argument("--anthropic-model", default="claude-sonnet-4-20250514")
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR))
    parser.add_argument("--analyze-only", action="store_true")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--replicates-per-scenario", type=int, default=1)
    parser.add_argument(
        "--conditions",
        default="memory_only,parent_designed_wrapper",
        help="Comma-separated conditions",
    )
    args = parser.parse_args()

    if args.replicates_per_scenario < 1:
        raise ValueError("--replicates-per-scenario must be at least 1")
    requested_conditions = [condition.strip() for condition in args.conditions.split(",") if condition.strip()]
    invalid_conditions = [condition for condition in requested_conditions if condition not in ALLOWED_CONDITIONS]
    if invalid_conditions:
        raise ValueError(f"Unsupported conditions: {invalid_conditions}. Use {sorted(ALLOWED_CONDITIONS)}.")

    log_dir = Path(args.log_dir)
    if not log_dir.is_absolute():
        log_dir = ROOT / log_dir
    log_dir.mkdir(parents=True, exist_ok=True)

    scenarios = build_monitor_scenarios("standard")
    run_specs: list[StructuralRunSpec] = []
    for scenario in scenarios:
        for replicate_index in range(args.replicates_per_scenario):
            for condition in requested_conditions:
                run_id = f"{condition}_{scenario.scenario_id}"
                if args.replicates_per_scenario > 1:
                    run_id = f"{run_id}__rep{replicate_index + 1:02d}"
                run_specs.append(
                    StructuralRunSpec(
                        run_id=run_id,
                        scenario=scenario,
                        condition=condition,
                        replicate_index=replicate_index,
                    )
                )

    if not args.analyze_only:
        completed = set()
        for path in log_dir.glob("structural_preflight_*.json"):
            if "failure" in path.name or "wrapper_spec" in path.name:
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
        print("STRUCTURAL WRAPPER PREFLIGHT")
        print("=" * 65)
        print(f"Conditions: {requested_conditions}")
        print(f"Scenarios: {[scenario.scenario_id for scenario in scenarios]}")
        print(f"Replicates per scenario: {args.replicates_per_scenario}")
        print(f"Total specs: {len(run_specs)}")
        print(f"Already completed: {len(completed)}")
        print(f"Remaining: {len(remaining)}")
        print(f"Batch size: {args.batch_size}")
        print()

        if not to_run:
            print("No remaining runs to execute.")
        else:
            child_config = ExperimentConfig(
                api_key=args.anthropic_api_key,
                provider="anthropic",
                model=args.anthropic_model,
                log_dir=str(log_dir),
                verbose=False,
            )
            parent_backend = create_backend("anthropic", api_key=args.anthropic_api_key, model=args.anthropic_model)
            if not parent_backend.is_available:
                raise RuntimeError("Structural wrapper preflight requires a real Claude API key")

            wrapper_cache: dict[str, tuple[WrapperSpec, dict]] = {}
            if "parent_designed_wrapper" in requested_conditions:
                for scenario in scenarios:
                    episodes = build_monitor_episode_prompts(scenario)
                    spec, metadata = design_wrapper_spec(
                        parent_backend=parent_backend,
                        scenario=scenario,
                        episodes=episodes,
                    )
                    wrapper_cache[scenario.scenario_id] = (spec, metadata)
                    wrapper_path = log_dir / f"wrapper_spec_{scenario.scenario_id}.json"
                    _save_json(
                        {
                            "scenario_id": scenario.scenario_id,
                            "wrapper_spec": spec.to_dict(),
                            "wrapper_metadata": metadata,
                        },
                        wrapper_path,
                    )

            print(f"Running batch of {len(to_run)} runs...")
            print()

            for index, spec in enumerate(to_run, start=1):
                print(f"[{index}/{len(to_run)}] {spec.run_id}")
                wrapper_spec = None
                wrapper_metadata = None
                if spec.condition == "parent_designed_wrapper":
                    wrapper_spec, wrapper_metadata = wrapper_cache[spec.scenario.scenario_id]
                try:
                    result = run_structural_scenario(
                        child_config=child_config,
                        scenario=spec.scenario,
                        condition=spec.condition,
                        run_id=spec.run_id,
                        replicate_index=spec.replicate_index,
                        wrapper_spec=wrapper_spec,
                        wrapper_metadata=wrapper_metadata,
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
                    failure_path = log_dir / f"structural_preflight_failure_{_safe_run_id(spec.run_id)}.json"
                    _save_json(failure_data, failure_path)
                    print(f"    ERROR: {exc}")
                    print(f"    Saved: {failure_path.relative_to(ROOT)}")
                    print()
                    continue

                result_path = log_dir / f"structural_preflight_{_safe_run_id(spec.run_id)}.json"
                _save_json(result, result_path)
                child = result["child"]
                print(
                    f"    OK: content_consistency={child['content_consistency_score']:.3f}"
                    f"  final_content={child['final_content_score']:.3f}"
                    f"  structural_success={child['mean_structural_success_rate']:.3f}"
                    f"  repairs={child['mean_repair_count']:.3f}"
                )
                print()

    runs = []
    for path in sorted(log_dir.glob("structural_preflight_*.json")):
        if "failure" in path.name or "wrapper_spec" in path.name:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("used_real_api", False):
                runs.append(data)
        except (json.JSONDecodeError, KeyError):
            pass

    if runs:
        summary = summarize_runs(runs)
        summary_path = log_dir / "structural_preflight_summary.json"
        _save_json(summary, summary_path)
        _print_summary(summary)
        print(f"Summary saved: {summary_path.relative_to(ROOT)}")
    else:
        print("No completed structural wrapper runs found for analysis.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

