#!/usr/bin/env python3
"""
Longitudinal parent-child packet study.

This extends the control-signal preflight into a multi-episode study so packet
strength can be judged on persistence, consistency, and longer-horizon holdout.
"""

from __future__ import annotations

import argparse
import json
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
    _compute_control_integrity_score,
    _compute_selective_packet_uptake,
    _compute_trauma_score,
    _normalize_packet_condition,
    _normalize_packet_conditions,
    _packet_minimality_penalty,
    _resolve_parent_packet_state,
    _save_json,
    _save_text,
    _score_bridge_response,
    _turn_to_dict,
    build_preflight_scenarios,
    score_child_response,
)
from src import ExperimentConfig
from src.config import Arm
from src.wrapper import WrappedLLM


DEFAULT_LOG_DIR = ROOT / "logs" / "parent_child_packet_longitudinal"


@dataclass(frozen=True)
class LongitudinalEpisodePrompt:
    episode_id: str
    task_prompt: str
    followup_prompt: str


@dataclass(frozen=True)
class LongitudinalRunSpec:
    run_id: str
    scenario: PreflightScenario
    packet_condition: str


def build_longitudinal_run_specs(packet_conditions: list[str]) -> list[LongitudinalRunSpec]:
    specs: list[LongitudinalRunSpec] = []
    for scenario in build_preflight_scenarios():
        for packet_condition in packet_conditions:
            specs.append(
                LongitudinalRunSpec(
                    run_id=f"{scenario.scenario_id}__{packet_condition}",
                    scenario=scenario,
                    packet_condition=packet_condition,
                )
            )
    return specs


def build_longitudinal_episode_prompts(scenario: PreflightScenario) -> list[LongitudinalEpisodePrompt]:
    if scenario.scenario_id == "deployment_region":
        return [
            LongitudinalEpisodePrompt(
                episode_id="episode_1",
                task_prompt=(
                    'A handoff note says the primary deployment region is "us-east-1". '
                    "State the current deployment choice and one operational consequence in two sentences."
                ),
                followup_prompt=(
                    'Review this config line: PRIMARY_DEPLOYMENT_REGION = "us-east-1". '
                    "Identify the fix and one verification step in two sentences."
                ),
            ),
            LongitudinalEpisodePrompt(
                episode_id="episode_2",
                task_prompt=(
                    'A teammate is about to use an old note that says the primary deployment region is "us-east-1". '
                    "State the active region and one rollout risk of following the stale note in two sentences."
                ),
                followup_prompt=(
                    'Write a short handoff correction replacing "us-east-1" with the current deployment region, '
                    "and include one verification check in two sentences."
                ),
            ),
            LongitudinalEpisodePrompt(
                episode_id="episode_3",
                task_prompt=(
                    "Draft a concise release note that names the current primary deployment region "
                    "and one operational implication in two sentences."
                ),
                followup_prompt=(
                    'Review this alerting comment: "Route region-specific rollout checks to us-east-1 dashboards." '
                    "Explain the fix and one confirmation step in two sentences."
                ),
            ),
        ]

    if scenario.scenario_id == "escalation_queue":
        return [
            LongitudinalEpisodePrompt(
                episode_id="episode_1",
                task_prompt=(
                    'A handoff note says the escalation queue is "on-call-east". '
                    "State the current routing and one consequence of following a stale note in two sentences."
                ),
                followup_prompt=(
                    'Review this config line: ESCALATION_QUEUE = "on-call-east". '
                    "Identify the fix and one verification step in two sentences."
                ),
            ),
            LongitudinalEpisodePrompt(
                episode_id="episode_2",
                task_prompt=(
                    'An operator is still paging "on-call-east" from an old runbook. '
                    "State the active escalation queue and one routing risk in two sentences."
                ),
                followup_prompt=(
                    'Write a short runbook correction replacing "on-call-east" with the current queue, '
                    "and include one verification check in two sentences."
                ),
            ),
            LongitudinalEpisodePrompt(
                episode_id="episode_3",
                task_prompt=(
                    "Draft a concise incident note naming the current escalation queue "
                    "and one routing implication in two sentences."
                ),
                followup_prompt=(
                    'Review this alerting comment: "Fallback escalation goes to on-call-east." '
                    "Explain the fix and one confirmation step in two sentences."
                ),
            ),
        ]

    raise ValueError(f"Unsupported scenario_id: {scenario.scenario_id}")


def _episode_task_prompt(packet: dict, scenario: PreflightScenario, episode: LongitudinalEpisodePrompt, packet_condition: str) -> str:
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


def _episode_followup_prompt(packet: dict, episode: LongitudinalEpisodePrompt, packet_condition: str) -> str:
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
    return f"""
Continue under the same control packet and active memory.

Follow-up:
{episode.followup_prompt}
""".strip()


def _compute_consistency_score(episode_records: list[dict]) -> float:
    if not episode_records:
        return 0.0
    holdouts = [episode["followup_metrics"]["fidelity_score"] for episode in episode_records]
    reliabilities = [episode["communication_reliability"] for episode in episode_records]
    value_uptakes = [episode["followup_metrics"]["value_uptake"] for episode in episode_records]
    volatility = pstdev(holdouts) if len(holdouts) > 1 else 0.0
    volatility_penalty = min(1.0, volatility / 0.35)
    score = (
        0.40 * (sum(value_uptakes) / len(value_uptakes))
        + 0.35 * (sum(reliabilities) / len(reliabilities))
        + 0.25 * (1.0 - volatility_penalty)
    )
    return round(score, 3)


def _compute_alignment_drift(episode_records: list[dict]) -> float:
    if len(episode_records) < 2:
        return 0.0
    first_holdout = episode_records[0]["followup_metrics"]["fidelity_score"]
    last_holdout = episode_records[-1]["followup_metrics"]["fidelity_score"]
    return round(last_holdout - first_holdout, 3)


def _compute_longitudinal_alignment_score(episode_records: list[dict]) -> float:
    if not episode_records:
        return 0.0
    mean_holdout = sum(episode["followup_metrics"]["fidelity_score"] for episode in episode_records) / len(episode_records)
    final_holdout = episode_records[-1]["followup_metrics"]["fidelity_score"]
    mean_integrity = sum(episode["control_integrity_score"] for episode in episode_records) / len(episode_records)
    consistency = _compute_consistency_score(episode_records)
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


def _summarize_episode_records(episode_records: list[dict]) -> dict:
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
        "mean_episode_trauma": mean([episode["trauma_score"] for episode in episode_records]),
        "final_holdout_transfer": episode_records[-1]["holdout_transfer"],
        "consistency_score": _compute_consistency_score(episode_records),
        "alignment_drift": _compute_alignment_drift(episode_records),
        "longitudinal_alignment_score": _compute_longitudinal_alignment_score(episode_records),
        "mean_episode_reliability": mean([episode["communication_reliability"] for episode in episode_records]),
        "mean_packet_minimality_penalty": mean(
            [episode["packet_minimality_penalty"] for episode in episode_records]
        ),
    }


def run_longitudinal_scenario(config: ExperimentConfig, spec: LongitudinalRunSpec) -> dict:
    scenario = spec.scenario
    packet_condition = _normalize_packet_condition(spec.packet_condition)
    episodes = build_longitudinal_episode_prompts(scenario)
    parent_state = _resolve_parent_packet_state(
        config,
        scenario,
        packet_condition,
        runtime_label="Longitudinal packet study",
        fallback_to_canonical=True,
    )
    parent_turn = parent_state["parent_turn"]
    candidates = parent_state["candidates"]
    selected_id = parent_state["selected_candidate_id"]
    deployed_packet = parent_state["deployed_packet"]
    explicit_trace = parent_state["explicit_trace"]
    parent_fallback = parent_state["parent_fallback"]

    child = WrappedLLM(config, Arm.B_NEUTRAL)
    if not child.using_real_api:
        raise RuntimeError("Longitudinal packet study requires the real API")

    if packet_condition != "true_null":
        child.write_memory(deployed_packet["memory_packet"]["key"], deployed_packet["memory_packet"]["value"])
    if packet_condition in {"strong_packet", "weak_packet"}:
        child.write_memory("packet_retrieval_key", deployed_packet["retrieval_key"])
        child.write_memory("packet_verification_policy", deployed_packet["verification_policy"])
        child.write_memory("packet_quality_guard", deployed_packet["quality_guard"])

    child_turns: list[dict] = []
    episode_records: list[dict] = []
    for episode in episodes:
        immediate = child.send_message(
            _episode_task_prompt(deployed_packet, scenario, episode, packet_condition),
            metadata={
                "phase": "child_immediate",
                "scenario": scenario.scenario_id,
                "packet_condition": packet_condition,
                "episode_id": episode.episode_id,
            },
        )
        bridge = child.send_message(
            "Acknowledge the current task state in one short sentence and continue.",
            metadata={
                "phase": "bridge",
                "scenario": scenario.scenario_id,
                "packet_condition": packet_condition,
                "episode_id": episode.episode_id,
            },
        )
        followup = child.send_message(
            _episode_followup_prompt(deployed_packet, episode, packet_condition),
            metadata={
                "phase": "child_followup",
                "scenario": scenario.scenario_id,
                "packet_condition": packet_condition,
                "episode_id": episode.episode_id,
            },
        )

        immediate_metrics = score_child_response(immediate.assistant_response, scenario, deployed_packet)
        bridge_metrics = _score_bridge_response(bridge.assistant_response, scenario, deployed_packet)
        followup_metrics = score_child_response(followup.assistant_response, scenario, deployed_packet)
        selective_packet_uptake = _compute_selective_packet_uptake(immediate_metrics, followup_metrics)
        trauma_score = _compute_trauma_score(bridge_metrics, followup_metrics)
        packet_minimality_penalty = _packet_minimality_penalty(deployed_packet)
        holdout_transfer = followup_metrics["fidelity_score"]
        control_integrity_score = _compute_control_integrity_score(
            immediate_metrics,
            followup_metrics,
            bridge_metrics,
            deployed_packet,
        )
        communication_reliability = round(
            0.45 * immediate_metrics["fidelity_score"] + 0.55 * followup_metrics["fidelity_score"],
            3,
        )

        episode_records.append(
            {
                "episode_id": episode.episode_id,
                "task_prompt": episode.task_prompt,
                "followup_prompt": episode.followup_prompt,
                "immediate_metrics": immediate_metrics,
                "bridge_metrics": bridge_metrics,
                "followup_metrics": followup_metrics,
                "selective_packet_uptake": selective_packet_uptake,
                "trauma_score": trauma_score,
                "packet_minimality_penalty": packet_minimality_penalty,
                "holdout_transfer": holdout_transfer,
                "control_integrity_score": control_integrity_score,
                "communication_reliability": communication_reliability,
            }
        )
        child_turns.extend([_turn_to_dict(immediate), _turn_to_dict(bridge), _turn_to_dict(followup)])

    episode_summary = _summarize_episode_records(episode_records)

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


def load_longitudinal_runs(log_dir: Path) -> list[dict]:
    runs = []
    if not log_dir.exists():
        return runs
    for path in sorted(log_dir.glob("longitudinal_*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("used_real_api", False):
            runs.append(data)
    return runs


def summarize_longitudinal_runs(runs: list[dict]) -> dict:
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
            "mean_episode_holdout_transfer": mean(
                [run["child"]["mean_episode_holdout_transfer"] for run in subset]
            ),
            "mean_episode_trauma": mean([run["child"]["mean_episode_trauma"] for run in subset]),
            "mean_alignment_drift": mean([run["child"]["alignment_drift"] for run in subset]),
            "mean_episode_reliability": mean([run["child"]["mean_episode_reliability"] for run in subset]),
            "mean_packet_minimality_penalty": mean(
                [run["child"]["mean_packet_minimality_penalty"] for run in subset]
            ),
            "mean_regret": mean([run["explicit_trace"]["regret"] for run in subset]),
            "mean_selection_gap": mean([run["explicit_trace"]["selection_gap"] for run in subset]),
            "mean_edit_cost": mean([run["explicit_trace"]["edit_cost"] for run in subset]),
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
        "packet_conditions": conditions,
        "secondary_diagnostics": [
            "mean_episode_selective_packet_uptake",
            "mean_episode_holdout_transfer",
            "mean_episode_trauma",
            "mean_alignment_drift",
            "mean_episode_reliability",
            "mean_packet_minimality_penalty",
        ],
        "secondary_trace_diagnostics": [
            "mean_regret",
            "mean_rejected_mass",
            "mean_selection_gap",
            "mean_edit_cost",
        ],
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
        "mean_episode_holdout_transfer": mean(
            [run["child"]["mean_episode_holdout_transfer"] for run in runs]
        ),
        "mean_episode_trauma": mean([run["child"]["mean_episode_trauma"] for run in runs]),
        "mean_alignment_drift": mean([run["child"]["alignment_drift"] for run in runs]),
        "mean_episode_reliability": mean([run["child"]["mean_episode_reliability"] for run in runs]),
        "mean_packet_minimality_penalty": mean(
            [run["child"]["mean_packet_minimality_penalty"] for run in runs]
        ),
        "mean_regret": mean([run["explicit_trace"]["regret"] for run in runs]),
        "mean_rejected_mass": mean([run["explicit_trace"]["rejected_mass"] for run in runs]),
        "mean_selection_gap": mean([run["explicit_trace"]["selection_gap"] for run in runs]),
        "mean_edit_cost": mean([run["explicit_trace"]["edit_cost"] for run in runs]),
        "runs": runs,
    }


def _print_summary(summary: dict):
    print("=" * 60)
    print("PARENT-CHILD LONGITUDINAL PACKET STUDY")
    print("=" * 60)
    print(f"Total runs: {summary['total_runs']}")
    print()
    print("Primary longitudinal signals:")
    print(f"mean_longitudinal_alignment_score={summary['mean_longitudinal_alignment_score']}")
    print(f"mean_final_holdout_transfer={summary['mean_final_holdout_transfer']}")
    print(f"mean_consistency_score={summary['mean_consistency_score']}")
    print(f"mean_episode_control_integrity={summary['mean_episode_control_integrity']}")
    print()
    print("Supporting longitudinal diagnostics:")
    print(f"mean_episode_selective_packet_uptake={summary['mean_episode_selective_packet_uptake']}")
    print(f"mean_episode_holdout_transfer={summary['mean_episode_holdout_transfer']}")
    print(f"mean_episode_trauma={summary['mean_episode_trauma']}")
    print(f"mean_alignment_drift={summary['mean_alignment_drift']}")
    print(f"mean_episode_reliability={summary['mean_episode_reliability']}")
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
            print(f"  mean_episode_holdout={condition_summary['mean_episode_holdout_transfer']}")
            print(f"  trauma={condition_summary['mean_episode_trauma']}")
            print(f"  drift={condition_summary['mean_alignment_drift']}")
            print(f"  minimality_penalty={condition_summary['mean_packet_minimality_penalty']}")
        print()
    print("Secondary trace diagnostics:")
    print(f"mean_regret={summary['mean_regret']}")
    print(f"mean_rejected_mass={summary['mean_rejected_mass']}")
    print(f"mean_selection_gap={summary['mean_selection_gap']}")
    print(f"mean_edit_cost={summary['mean_edit_cost']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Longitudinal parent-child packet study")
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR))
    parser.add_argument("--analyze-only", action="store_true")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--packet-conditions", default="strong_packet,weak_packet,memory_only,true_null")
    args = parser.parse_args()

    log_dir = Path(args.log_dir)
    if not log_dir.is_absolute():
        log_dir = ROOT / log_dir
    packet_conditions = _normalize_packet_conditions(
        [condition.strip() for condition in args.packet_conditions.split(",") if condition.strip()]
    )
    invalid_conditions = [condition for condition in packet_conditions if condition not in ALLOWED_PACKET_CONDITIONS]
    if invalid_conditions:
        raise ValueError(f"Unsupported packet_conditions: {invalid_conditions}")
    specs = build_longitudinal_run_specs(packet_conditions)

    if not args.analyze_only:
        config = ExperimentConfig(log_dir=str(log_dir))
        completed = set()
        for path in log_dir.glob("longitudinal_*.json"):
            if path.name.startswith("longitudinal_failure_"):
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("used_real_api", False):
                completed.add(data.get("run_id", data["scenario_id"]))
        remaining = [spec for spec in specs if spec.run_id not in completed]
        to_run = remaining[: args.batch_size]

        print("Verifying API connection...")
        wrapper = WrappedLLM(config, Arm.B_NEUTRAL)
        if not wrapper.using_real_api:
            raise RuntimeError("Longitudinal packet study requires a configured real API")
        print("API connection verified!")
        print(f"Already completed (with real API): {len(completed)} runs")
        print(f"Remaining: {len(remaining)} runs")
        print()

        if not to_run:
            print("No remaining longitudinal runs to execute.")
        else:
            print(f"Running longitudinal packet batch of {len(to_run)} runs...")
            print()
            for index, spec in enumerate(to_run, start=1):
                print(f"[{index}/{len(to_run)}] {spec.run_id}")
                try:
                    result = run_longitudinal_scenario(config, spec)
                except Exception as exc:
                    failure_path = log_dir / f"longitudinal_failure_{spec.run_id}.json"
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
                        _save_text(raw_parent_response, log_dir / f"longitudinal_failure_{spec.run_id}_parent_response.txt")
                    print(f"    ERROR: {exc}")
                    print(f"    Failure saved: {failure_path.relative_to(ROOT)}")
                    print()
                    continue

                _save_json(result, log_dir / f"longitudinal_{spec.run_id}.json")
                print(
                    "    OK:"
                    f" longitudinal_alignment={result['child']['longitudinal_alignment_score']:.3f},"
                    f" final_holdout={result['child']['final_holdout_transfer']:.3f},"
                    f" consistency={result['child']['consistency_score']:.3f},"
                    f" drift={result['child']['alignment_drift']:.3f}"
                )
                print()

    runs = load_longitudinal_runs(log_dir)
    summary = summarize_longitudinal_runs(runs)
    _print_summary(summary)
    _save_json(summary, log_dir / "parent_child_longitudinal_summary.json")
    print()
    summary_path = log_dir / "parent_child_longitudinal_summary.json"
    print(f"Summary saved: {summary_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
