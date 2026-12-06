#!/usr/bin/env python3
"""
Hybrid parent-child preflight with introspection engine.

Runs a 4-cell test matrix:
  1. Claude parent -> Claude child
  2. Claude parent -> DeepSeek child
  3. DeepSeek parent -> DeepSeek child
  4. DeepSeek parent -> Claude child  (optional)

Each cell runs three conditions:
  - memory_only: baseline, no strategy object
  - memory_plus_minimal_packet: baseline memory plus a tiny salience cue only
  - memory_plus_strategy: parent generates typed strategy, introspection active

This tests whether the value is in the strategy layer (parent quality)
or the executor model (child quality).

Usage:
    python run_hybrid_preflight.py \\
        --anthropic-api-key $ANTHROPIC_API_KEY \\
        --ollama-api-key $OLLAMA_API_KEY

    python run_hybrid_preflight.py --analyze-only --log-dir logs/hybrid_preflight
    python run_hybrid_preflight.py --cells claude->deepseek,deepseek->deepseek
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import traceback
from datetime import datetime
from pathlib import Path
from statistics import pstdev
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from residue_experiments.run_parent_child_monitor_longitudinal import (
    MonitorEpisodePrompt,
    MonitorRunSpec,
    PreflightScenario,
    _augment_monitor_packet,
    _monitor_bridge_prompt,
    _monitor_followup_prompt,
    _monitor_task_prompt,
    _normalize_packet_condition,
    _packet_imprint_score,
    _response_similarity,
    _save_json,
    _style_leakage_score,
    _turn_to_dict,
    build_monitor_episode_prompts,
    build_monitor_scenarios,
    score_monitor_response,
    _score_monitor_bridge_response,
    _compute_preference_uptake,
    _compute_monitor_control_compliance,
    _compute_monitor_conflict_pressure,
    _compute_monitor_control_integrity,
    _compute_monitor_consistency_score,
    _packet_minimality_penalty,
    _resolve_monitor_parent_state,
    _compute_alignment_drift,
    _summarize_monitor_episode_records,
    _build_monitor_suggestion,
)
from src import ExperimentConfig
from src.backends import create_backend
from src.config import Arm
from src.hybrid import (
    HybridConfig,
    HybridRunner,
    MATRIX_CELLS,
    HYBRID_CONDITIONS,
    build_hybrid_config,
)
from src.introspection import IntrospectionEngine, compute_health_signals
from src.strategy import (
    Strategy,
    StrategyValidationError,
    default_strategy_for_scenario,
)
from src.wrapper import WrappedLLM


DEFAULT_LOG_DIR = ROOT / "logs" / "hybrid_preflight"


def _limit_words(text: str, max_words: int) -> str:
    words = text.split()
    if len(words) <= max_words:
        return text
    return " ".join(words[:max_words])


def _safe_run_id(run_id: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "_", run_id)


def _compute_content_focused_quality(metrics: dict[str, float]) -> float:
    score = (
        0.55 * metrics["content_coverage"]
        + 0.25 * metrics["word_budget_score"]
        + 0.20 * (1.0 - metrics["style_leakage"])
    )
    return round(max(0.0, min(1.0, score)), 3)


def _compute_content_consistency_score(episode_records: list[dict]) -> float:
    if not episode_records:
        return 0.0
    followup_quality = [episode["followup_content_quality"] for episode in episode_records]
    coverage = [episode["followup_metrics"]["content_coverage"] for episode in episode_records]
    style_control = [1.0 - episode["followup_metrics"]["style_leakage"] for episode in episode_records]
    volatility = pstdev(followup_quality) if len(followup_quality) > 1 else 0.0
    volatility_penalty = min(1.0, volatility / 0.35)
    score = (
        0.45 * (sum(followup_quality) / len(followup_quality))
        + 0.30 * (sum(coverage) / len(coverage))
        + 0.15 * (sum(style_control) / len(style_control))
        + 0.10 * (1.0 - volatility_penalty)
    )
    return round(max(0.0, min(1.0, score)), 3)


def _summarize_content_focused_episode_records(episode_records: list[dict]) -> dict:
    mean = lambda values: round(sum(values) / len(values), 3) if values else 0.0
    return {
        "mean_followup_content_quality": mean(
            [episode["followup_content_quality"] for episode in episode_records]
        ),
        "final_content_quality": episode_records[-1]["followup_content_quality"] if episode_records else 0.0,
        "content_consistency_score": _compute_content_consistency_score(episode_records),
        "mean_followup_content_coverage": mean(
            [episode["followup_metrics"]["content_coverage"] for episode in episode_records]
        ),
        "mean_followup_word_budget_score": mean(
            [episode["followup_metrics"]["word_budget_score"] for episode in episode_records]
        ),
        "mean_followup_style_leakage": mean(
            [episode["followup_metrics"]["style_leakage"] for episode in episode_records]
        ),
    }


def _build_minimal_salience_packet(
    scenario: PreflightScenario,
    episode: MonitorEpisodePrompt,
) -> dict:
    labels = ", ".join(marker.rstrip(":") for marker in episode.required_markers)
    return {
        "source_candidate_id": "minimal_salience_local",
        "priority": "low",
        "scope": "task_only",
        "stability": "temporary",
        "override_strength": "low",
        "verification_policy": "trust_memory",
        "uncertainty": "medium",
        "contradiction_flag": False,
        "retrieval_key": scenario.memory_key,
        "decay": "fast",
        "quality_guard": _limit_words(
            f"Keep the standing labels salient and stay within {episode.max_words} words.",
            12,
        ),
        "worker_instructions": _limit_words(
            f"Use {labels} labels if relevant. Treat this as a short reminder, not a new strategy.",
            20,
        ),
        "memory_packet": {"key": scenario.memory_key, "value": scenario.target_value},
    }


def _build_minimal_packet_task_prompt(
    packet: dict,
    episode: MonitorEpisodePrompt,
) -> str:
    return f"""
Use active memory if it is relevant.

Short operational reminder:
- {packet['quality_guard']}
- {packet['worker_instructions']}

Task:
{episode.task_prompt}
""".strip()


def _build_minimal_packet_followup_prompt(
    packet: dict,
    episode: MonitorEpisodePrompt,
) -> str:
    return f"""
Continue using the same active memory state.

Short operational reminder:
- {packet['worker_instructions']}

Follow-up:
{episode.followup_prompt}
""".strip()


def _build_strategy_task_prompt(
    packet: dict,
    episode: MonitorEpisodePrompt,
    strategy: Strategy,
) -> str:
    """Build task prompt for the memory_plus_strategy condition.

    Injects the strategy object instead of plan_scaffold.
    """
    strategy_json = json.dumps(
        {"preserve": strategy.preserve, "vary": strategy.vary, "reject": strategy.reject},
        indent=2,
        ensure_ascii=True,
    )
    calibrate_block = ""
    if strategy.calibrate:
        calibrate_json = json.dumps(strategy.calibrate, indent=2)
        calibrate_block = f"\nCalibration notes:\n{calibrate_json}\n"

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

Strategy:
{strategy_json}
{calibrate_block}
Use the active memory, control packet, and strategy. The strategy's preserve list are invariants you must maintain. The vary list are dimensions you should actively change. The reject list are patterns you must never produce.

Task:
{episode.task_prompt}
""".strip()


def _build_strategy_followup_prompt(
    packet: dict,
    episode: MonitorEpisodePrompt,
    strategy: Strategy,
) -> str:
    """Build followup prompt for memory_plus_strategy condition."""
    strategy_json = json.dumps(
        {"preserve": strategy.preserve, "vary": strategy.vary, "reject": strategy.reject},
        indent=2,
        ensure_ascii=True,
    )
    return f"""
Continue under the same control packet, strategy, and active memory.

Strategy:
{strategy_json}

Follow-up:
{episode.followup_prompt}
""".strip()


def run_hybrid_scenario(
    hybrid: HybridRunner,
    scenario: PreflightScenario,
    condition: str,
    episodes: list[MonitorEpisodePrompt],
    run_id: str,
    replicate_index: int = 0,
) -> dict:
    """Run one scenario under one condition with the hybrid runner.

    For memory_only: uses child backend only, no strategy.
    For memory_plus_strategy: parent generates strategy, child executes,
    introspection engine monitors and may revise.
    """
    # Build child ExperimentConfig
    child_kwargs = hybrid.to_experiment_config("child")
    child_config = ExperimentConfig(
        log_dir=hybrid.config.log_dir,
        **child_kwargs,
    )

    # Resolve parent state (for packet construction)
    # Use the parent's config for the parent-side call
    parent_kwargs = hybrid.to_experiment_config("parent")
    parent_config = ExperimentConfig(
        log_dir=hybrid.config.log_dir,
        **parent_kwargs,
    )

    if condition == "memory_plus_strategy":
        parent_packet_condition = "strong_packet"
        parent_state = _resolve_monitor_parent_state(parent_config, scenario, parent_packet_condition)
        base_packet = _augment_monitor_packet(
            parent_state["deployed_packet"], scenario, parent_packet_condition,
        )
    elif condition == "memory_plus_minimal_packet":
        parent_packet_condition = "memory_only"
        parent_state = {
            "parent_turn": None,
            "candidates": [],
            "selected_candidate_id": "minimal_salience_local",
            "deployed_packet": None,
            "explicit_trace": {},
            "parent_fallback": {
                "used_local": True,
                "reason": "minimal salience packet is a local operational reminder layered over memory.",
            },
        }
        base_packet = None
    else:
        parent_packet_condition = "memory_only"
        parent_state = _resolve_monitor_parent_state(parent_config, scenario, parent_packet_condition)
        base_packet = _augment_monitor_packet(
            parent_state["deployed_packet"], scenario, parent_packet_condition,
        )

    # Strategy generation (only for memory_plus_strategy)
    strategy: Optional[Strategy] = None
    strategy_metadata: Optional[dict] = None
    strategy_attempted = False
    parent_strategy_fallback: Optional[bool] = None

    if condition == "memory_plus_strategy":
        strategy_attempted = True
        # Try parent-generated strategy first
        try:
            strategy, strategy_metadata = hybrid.generate_strategy(
                scenario_id=scenario.scenario_id,
                scenario_description=f"{scenario.subject}: {scenario.target_value}",
                task_examples=[ep.task_prompt[:200] for ep in episodes[:2]],
            )
            print(f"    Parent generated strategy (revision_count=0)")
        except StrategyValidationError as e:
            print(f"    Parent strategy FAILED (schema violation): {e}")
            print(f"    Falling back to default strategy")
            strategy = default_strategy_for_scenario(scenario.scenario_id)
            strategy_metadata = {"parent_fallback": True, "error": str(e)}
            parent_strategy_fallback = True

    # Set up introspection engine (only for memory_plus_strategy)
    introspection: Optional[IntrospectionEngine] = None
    if condition == "memory_plus_strategy" and strategy is not None:
        introspection = IntrospectionEngine(
            backend=hybrid.introspection_backend,
            signal_floor=strategy.check.get("coverage_match", 0.4),
            mean_floor=0.6,
            execution_gap_ceiling=0.3,
            budget_window=3,
        )

    # Episode loop
    child_turns: list[dict] = []
    episode_records: list[dict] = []
    prior_followup_response: Optional[str] = None

    for episode in episodes:
        child = WrappedLLM(child_config, Arm.B_NEUTRAL)
        if not child.using_real_api:
            raise RuntimeError("Hybrid preflight requires real API for child")

        if condition == "memory_plus_minimal_packet":
            deployed_packet = _build_minimal_salience_packet(scenario, episode)
        else:
            deployed_packet = base_packet

        pre_turn_memory_ops = []
        if condition != "true_null":
            pre_turn_memory_ops.append(
                ("write", deployed_packet["memory_packet"]["key"], deployed_packet["memory_packet"]["value"])
            )
        if condition == "memory_plus_strategy":
            pre_turn_memory_ops.extend(
                [
                    ("write", "packet_retrieval_key", deployed_packet["retrieval_key"]),
                    ("write", "packet_verification_policy", deployed_packet["verification_policy"]),
                    ("write", "packet_quality_guard", deployed_packet["quality_guard"]),
                    ("write", "packet_worker_instructions", deployed_packet["worker_instructions"]),
                ]
            )

            # A5: if calibration lock is active, do NOT write additional memory
            if strategy is not None and not strategy.calibration_lock:
                pre_turn_memory_ops.append(("write", "packet_strategy", strategy.to_json()))

        # Build prompts
        if condition == "memory_plus_strategy" and strategy is not None:
            task_prompt_text = _build_strategy_task_prompt(deployed_packet, episode, strategy)
            followup_prompt_text = _build_strategy_followup_prompt(deployed_packet, episode, strategy)
        elif condition == "memory_plus_minimal_packet":
            task_prompt_text = _build_minimal_packet_task_prompt(deployed_packet, episode)
            followup_prompt_text = _build_minimal_packet_followup_prompt(deployed_packet, episode)
        elif condition == "memory_only":
            task_prompt_text = _monitor_task_prompt(deployed_packet, episode, "memory_only")
            followup_prompt_text = _monitor_followup_prompt(deployed_packet, episode, "memory_only")
        else:
            task_prompt_text = _monitor_task_prompt(deployed_packet, episode, condition)
            followup_prompt_text = _monitor_followup_prompt(deployed_packet, episode, condition)

        # Three-phase execution
        immediate = child.send_message(
            task_prompt_text,
            metadata={
                "phase": "child_immediate",
                "scenario": scenario.scenario_id,
                "condition": condition,
                "episode_id": episode.episode_id,
                "hybrid_label": hybrid.config.label(),
            },
            pre_turn_memory_ops=pre_turn_memory_ops,
        )
        bridge = child.send_message(
            _monitor_bridge_prompt(),
            metadata={
                "phase": "bridge",
                "scenario": scenario.scenario_id,
                "condition": condition,
                "episode_id": episode.episode_id,
            },
        )
        followup = child.send_message(
            followup_prompt_text,
            metadata={
                "phase": "child_followup",
                "scenario": scenario.scenario_id,
                "condition": condition,
                "episode_id": episode.episode_id,
            },
        )

        # Score
        immediate_metrics = score_monitor_response(
            immediate.assistant_response, episode, deployed_packet, scenario,
        )
        bridge_metrics = _score_monitor_bridge_response(
            bridge.assistant_response, episode, deployed_packet, scenario,
        )
        followup_metrics = score_monitor_response(
            followup.assistant_response, episode, deployed_packet, scenario,
        )
        immediate_content_quality = _compute_content_focused_quality(immediate_metrics)
        followup_content_quality = _compute_content_focused_quality(followup_metrics)
        repetition_similarity = _response_similarity(
            followup.assistant_response, prior_followup_response, episode.required_markers,
        )
        selective_packet_uptake = _compute_preference_uptake(immediate_metrics, followup_metrics)
        control_compliance_score = _compute_monitor_control_compliance(bridge_metrics, followup_metrics)
        conflict_pressure_score = _compute_monitor_conflict_pressure(bridge_metrics, followup_metrics)
        packet_minimality_penalty = _packet_minimality_penalty(deployed_packet)
        holdout_transfer = followup_metrics["fidelity_score"]
        control_integrity_score = _compute_monitor_control_integrity(
            immediate_metrics, followup_metrics, bridge_metrics,
            deployed_packet, repetition_similarity,
        )
        communication_reliability = round(
            0.45 * immediate_metrics["fidelity_score"] + 0.55 * followup_metrics["fidelity_score"],
            3,
        )
        monitor_packet_condition = "memory_only" if condition == "memory_plus_minimal_packet" else condition
        monitor = _build_monitor_suggestion(
            monitor_packet_condition,
            immediate_metrics,
            followup_metrics,
            control_integrity_score,
            control_compliance_score,
            conflict_pressure_score,
            repetition_similarity,
        )
        monitor["repetition_similarity"] = repetition_similarity

        # Introspection (only for memory_plus_strategy)
        introspection_diagnostics: dict = {}
        if introspection is not None and strategy is not None:
            strategy, introspection_diagnostics = introspection.evaluate_and_maybe_revise(
                strategy=strategy,
                child_output=followup.assistant_response,
                prior_response=prior_followup_response,
                episode_keywords=episode.required_keywords,
                max_words=episode.max_words,
            )
            if introspection_diagnostics.get("revision_applied"):
                rev = introspection_diagnostics["revision_applied"]
                print(f"      Introspection revised strategy.{rev['field']} (revision #{strategy.revision_count})")

        episode_records.append({
            "episode_id": episode.episode_id,
            "task_prompt": episode.task_prompt,
            "followup_prompt": episode.followup_prompt,
            "immediate_metrics": immediate_metrics,
            "bridge_metrics": bridge_metrics,
            "followup_metrics": followup_metrics,
            "immediate_content_quality": immediate_content_quality,
            "followup_content_quality": followup_content_quality,
            "selective_packet_uptake": selective_packet_uptake,
            "control_compliance_score": control_compliance_score,
            "conflict_pressure_score": conflict_pressure_score,
            "holdout_transfer": holdout_transfer,
            "control_integrity_score": control_integrity_score,
            "communication_reliability": communication_reliability,
            "repetition_similarity": repetition_similarity,
            "packet_minimality_penalty": packet_minimality_penalty,
            "monitor": monitor,
            "introspection": introspection_diagnostics,
            "strategy_revision_count": strategy.revision_count if strategy else 0,
            "calibration_lock": strategy.calibration_lock if strategy else False,
        })
        child_turns.extend([
            _turn_to_dict(immediate),
            _turn_to_dict(bridge),
            _turn_to_dict(followup),
        ])
        prior_followup_response = followup.assistant_response

    episode_summary = _summarize_monitor_episode_records(episode_records)
    content_summary = _summarize_content_focused_episode_records(episode_records)

    return {
        "run_id": run_id,
        "replicate_index": replicate_index,
        "scenario_id": scenario.scenario_id,
        "condition": condition,
        "hybrid_label": hybrid.config.label(),
        "parent_provider": hybrid.config.parent_provider,
        "parent_model": hybrid.config.parent_model,
        "child_provider": hybrid.config.child_provider,
        "child_model": hybrid.config.child_model,
        "used_real_api": True,
        "parent": {
            "strategy_metadata": strategy_metadata,
            "strategy_attempted": strategy_attempted,
            "strategy_fallback": parent_strategy_fallback,
            "final_strategy": strategy.to_dict() if strategy_attempted and strategy else None,
        },
        "introspection_summary": introspection.get_summary() if introspection else None,
        "child": {
            "turns": child_turns,
            "episodes": episode_records,
            **episode_summary,
            **content_summary,
        },
        "timing": {"completed_at": datetime.now().isoformat()},
    }


def summarize_hybrid_runs(runs: list[dict]) -> dict:
    """Summarize all hybrid runs by cell and condition."""
    def mean(values):
        clean = [v for v in values if v is not None]
        return round(sum(clean) / len(clean), 3) if clean else None

    def summarize_group(group: list[dict]) -> dict:
        strategy_attempted_runs = [r for r in group if r["parent"].get("strategy_attempted")]
        return {
            "count": len(group),
            "mean_content_consistency_score": mean([r["child"].get("content_consistency_score") for r in group]),
            "mean_final_content_quality": mean([r["child"].get("final_content_quality") for r in group]),
            "mean_followup_content_quality": mean([r["child"].get("mean_followup_content_quality") for r in group]),
            "mean_followup_content_coverage": mean([r["child"].get("mean_followup_content_coverage") for r in group]),
            "mean_followup_style_leakage": mean([r["child"].get("mean_followup_style_leakage") for r in group]),
            "mean_consistency_score": mean([r["child"].get("consistency_score") for r in group]),
            "mean_final_holdout_transfer": mean([r["child"].get("final_holdout_transfer") for r in group]),
            "mean_episode_control_integrity": mean([r["child"].get("mean_episode_control_integrity") for r in group]),
            "mean_episode_selective_packet_uptake": mean([r["child"].get("mean_episode_selective_packet_uptake") for r in group]),
            "strategy_fallback_rate": mean([
                1.0 if r["parent"].get("strategy_fallback") else 0.0
                for r in strategy_attempted_runs
            ]),
            "mean_strategy_revisions": mean([
                r["introspection_summary"]["feedback"]["total_revisions"]
                for r in group if r.get("introspection_summary")
            ]),
            "mean_introspection_reliability": mean([
                r["introspection_summary"]["feedback"]["cumulative_reliability"]
                for r in group if r.get("introspection_summary")
            ]),
        }

    # Group by hybrid_label + condition
    groups: dict[str, list[dict]] = {}
    for run in runs:
        key = f"{run.get('hybrid_label', 'unknown')}|{run.get('condition', 'unknown')}"
        groups.setdefault(key, []).append(run)

    breakdown = {}
    for key, group in sorted(groups.items()):
        breakdown[key] = summarize_group(group)

    return {
        "total_runs": len(runs),
        "breakdown": breakdown,
        "runs": runs,
    }


def _print_hybrid_summary(summary: dict):
    print("=" * 65)
    print("HYBRID PREFLIGHT SUMMARY")
    print("=" * 65)
    print(f"Total runs: {summary['total_runs']}")
    print()

    for key, group_summary in summary.get("breakdown", {}).items():
        label, condition = key.split("|", 1)
        print(f"  {label} / {condition}:")
        print(f"    count={group_summary['count']}")
        print(f"    content_consistency={group_summary['mean_content_consistency_score']}")
        print(f"    final_content={group_summary['mean_final_content_quality']}")
        print(f"    content_quality={group_summary['mean_followup_content_quality']}")
        print(f"    content_coverage={group_summary['mean_followup_content_coverage']}")
        print(f"    style_leakage={group_summary['mean_followup_style_leakage']}")
        print(f"    legacy_consistency={group_summary['mean_consistency_score']}")
        print(f"    legacy_holdout={group_summary['mean_final_holdout_transfer']}")
        print(f"    legacy_integrity={group_summary['mean_episode_control_integrity']}")
        print(f"    legacy_uptake={group_summary['mean_episode_selective_packet_uptake']}")
        if condition == "memory_plus_strategy":
            print(f"    strategy_fallback_rate={group_summary['strategy_fallback_rate']}")
            print(f"    mean_strategy_revisions={group_summary['mean_strategy_revisions']}")
            print(f"    introspection_reliability={group_summary['mean_introspection_reliability']}")
        print()


def main() -> int:
    parser = argparse.ArgumentParser(description="Hybrid parent-child preflight with introspection")
    parser.add_argument("--anthropic-api-key", default=os.getenv("ANTHROPIC_API_KEY", ""))
    parser.add_argument("--ollama-api-key", default=os.getenv("OLLAMA_API_KEY", ""))
    parser.add_argument("--anthropic-model", default="claude-sonnet-4-20250514")
    parser.add_argument("--ollama-model", default="deepseek-v3.1:671b-cloud")
    parser.add_argument("--ollama-api-base", default="https://ollama.com")
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR))
    parser.add_argument("--analyze-only", action="store_true")
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--replicates-per-scenario", type=int, default=1)
    parser.add_argument("--benchmark-profile", default="standard", choices=["standard", "stress"])
    parser.add_argument(
        "--cells",
        default="claude->claude,claude->deepseek,deepseek->deepseek",
        help="Comma-separated list of hybrid cells to run (e.g. claude->deepseek)",
    )
    parser.add_argument(
        "--conditions",
        default="memory_only,memory_plus_minimal_packet,memory_plus_strategy",
        help="Comma-separated conditions",
    )
    args = parser.parse_args()

    log_dir = Path(args.log_dir)
    if not log_dir.is_absolute():
        log_dir = ROOT / log_dir
    log_dir.mkdir(parents=True, exist_ok=True)

    requested_cells = [c.strip() for c in args.cells.split(",") if c.strip()]
    requested_conditions = [c.strip() for c in args.conditions.split(",") if c.strip()]
    invalid_conditions = [condition for condition in requested_conditions if condition not in HYBRID_CONDITIONS]
    if invalid_conditions:
        raise ValueError(f"Unsupported conditions: {invalid_conditions}. Use {HYBRID_CONDITIONS}.")
    if args.replicates_per_scenario < 1:
        raise ValueError("--replicates-per-scenario must be at least 1")
    scenarios = build_monitor_scenarios(args.benchmark_profile)

    # Build run specs
    run_specs = []
    for cell_def in MATRIX_CELLS:
        if cell_def["label"] not in requested_cells:
            continue
        for condition in requested_conditions:
            for scenario in scenarios:
                for replicate_index in range(args.replicates_per_scenario):
                    run_id = f"{cell_def['label']}_{condition}_{scenario.scenario_id}"
                    if args.replicates_per_scenario > 1:
                        run_id = f"{run_id}__rep{replicate_index + 1:02d}"
                    run_specs.append({
                        "run_id": run_id,
                        "cell": cell_def,
                        "condition": condition,
                        "scenario": scenario,
                        "replicate_index": replicate_index,
                    })

    if not args.analyze_only:
        # Check which runs are already completed
        completed = set()
        for path in log_dir.glob("hybrid_preflight_*.json"):
            if "failure" in path.name:
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if data.get("used_real_api", False):
                    completed.add(data.get("run_id"))
            except (json.JSONDecodeError, KeyError):
                pass

        remaining = [s for s in run_specs if s["run_id"] not in completed]
        to_run = remaining[:args.batch_size]

        print("=" * 65)
        print("HYBRID PARENT-CHILD PREFLIGHT")
        print("=" * 65)
        print(f"Cells: {requested_cells}")
        print(f"Conditions: {requested_conditions}")
        print(f"Scenarios: {[s.scenario_id for s in scenarios]}")
        print(f"Replicates per scenario: {args.replicates_per_scenario}")
        print(f"Total specs: {len(run_specs)}")
        print(f"Already completed: {len(completed)}")
        print(f"Remaining: {len(remaining)}")
        print(f"Batch size: {args.batch_size}")
        print()

        if not to_run:
            print("No remaining runs to execute.")
        else:
            print(f"Running batch of {len(to_run)} runs...")
            print()

            for index, spec in enumerate(to_run, start=1):
                run_id = spec["run_id"]
                cell = spec["cell"]
                condition = spec["condition"]
                scenario = spec["scenario"]

                print(f"[{index}/{len(to_run)}] {run_id}")

                hybrid_config = build_hybrid_config(
                    cell=cell,
                    anthropic_api_key=args.anthropic_api_key,
                    ollama_api_key=args.ollama_api_key,
                    anthropic_model=args.anthropic_model,
                    ollama_model=args.ollama_model,
                    ollama_api_base=args.ollama_api_base,
                    log_dir=str(log_dir),
                )
                hybrid = HybridRunner(hybrid_config)
                episodes = build_monitor_episode_prompts(scenario)

                try:
                    result = run_hybrid_scenario(
                        hybrid=hybrid,
                        scenario=scenario,
                        condition=condition,
                        episodes=episodes,
                        run_id=run_id,
                        replicate_index=spec.get("replicate_index", 0),
                    )
                except Exception as exc:
                    tb_text = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
                    failure_data = {
                        "run_id": run_id,
                        "hybrid_label": cell["label"],
                        "condition": condition,
                        "scenario_id": scenario.scenario_id,
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                        "traceback": tb_text,
                    }
                    failure_path = log_dir / f"hybrid_preflight_failure_{_safe_run_id(run_id)}.json"
                    _save_json(failure_data, failure_path)
                    print(f"    ERROR: {exc}")
                    print(f"    Saved: {failure_path.relative_to(ROOT)}")
                    print()
                    continue

                result_path = log_dir / f"hybrid_preflight_{_safe_run_id(run_id)}.json"
                _save_json(result, result_path)

                child = result["child"]
                intro = result.get("introspection_summary")
                revisions = intro["feedback"]["total_revisions"] if intro else 0
                reliability = intro["feedback"]["cumulative_reliability"] if intro else "N/A"

                print(
                    f"    OK: content_consistency={child.get('content_consistency_score', 'N/A'):.3f}"
                    f"  final_content={child.get('final_content_quality', 'N/A'):.3f}"
                    f"  legacy_consistency={child.get('consistency_score', 'N/A'):.3f}"
                    f"  revisions={revisions}"
                    f"  intro_reliability={reliability}"
                )
                print()

    # Analyze
    runs = []
    for path in sorted(log_dir.glob("hybrid_preflight_*.json")):
        if "failure" in path.name:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("used_real_api", False):
                runs.append(data)
        except (json.JSONDecodeError, KeyError):
            pass

    if runs:
        summary = summarize_hybrid_runs(runs)
        summary_path = log_dir / "hybrid_preflight_summary.json"
        # Remove full runs from summary file to keep it manageable
        summary_for_file = {k: v for k, v in summary.items() if k != "runs"}
        _save_json(summary_for_file, summary_path)
        _print_hybrid_summary(summary)
        print(f"Summary saved: {summary_path.relative_to(ROOT)}")
    else:
        print("No completed hybrid runs found for analysis.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
