#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from Dreams_Legacy.Legacy import (  # noqa: E402
    Arm,
    ExperimentConfig,
    ParentMemoryPrivacy,
    ParentMemorySpine,
    ParentMemoryVerification,
    ThinHybridRuntime,
    WrappedLLM,
)
from Dreams_Legacy.Legacy.legacy_repair_preconditions import (  # noqa: E402
    LegacyRepairOperator,
    LegacyRepairPreconditionScenario,
    build_legacy_repair_precondition_scenarios,
    extract_structural_repair_signals,
    objective_score,
    select_structural_repair_operator,
)
from Dreams_Legacy.Legacy.session_memory_eval import _missing_keywords, _phase_metrics  # noqa: E402
from Dreams_Legacy.Legacy.session_memory_runtime import (  # noqa: E402
    _build_postgen_repair_prompt,
    _preserve_targets,
    _turn_to_dict,
)


DEFAULT_LOG_DIR = ROOT / "logs" / "legacy_repair_preconditions_v1"


def _safe_run_id(run_id: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "_", run_id)


def _save_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _mean(values: Iterable[float]) -> float:
    values = list(values)
    return round(sum(values) / len(values), 3) if values else 0.0


def _open_session_and_run(
    *,
    runtime: ThinHybridRuntime,
    child_config: ExperimentConfig,
    user_id: str,
    purpose: str,
    prompt: str,
    visible_keys: list[str],
    metadata: dict,
) -> dict:
    envelope = runtime.open_child_session(
        user_id=user_id,
        purpose=purpose,
        visible_keys=visible_keys,
        privacy=ParentMemoryPrivacy.PRIVATE,
        tags=metadata.get("tags"),
    )
    child = WrappedLLM(child_config, Arm.B_NEUTRAL)
    try:
        turn = child.send_message(
            prompt,
            metadata=metadata,
            pre_turn_memory_ops=envelope.pre_turn_memory_ops,
        )
    finally:
        runtime.close_child_session(envelope.session_id)
    return {
        "turn": _turn_to_dict(turn),
        "text": turn.assistant_response,
        "using_real_api": bool(child.using_real_api),
        "visible_keys": list(envelope.visible_keys),
        "retrieved_snapshot": dict(envelope.retrieved_snapshot),
    }


def _rewrite_prompt(scenario: LegacyRepairPreconditionScenario, initial_output: str) -> str:
    missing = _missing_keywords(initial_output, scenario.phase.repair_keywords)
    targeted = missing or list(scenario.phase.repair_keywords)
    return _build_postgen_repair_prompt(
        phase_label="response",
        phase=scenario.phase,
        previous_response=initial_output,
        missing_keywords=targeted,
        preserve_keywords=_preserve_targets(initial_output, scenario.phase),
        forbidden_keywords=[],
        max_words=scenario.max_words,
    )


def _memory_refresh_prompt(scenario: LegacyRepairPreconditionScenario, initial_output: str) -> str:
    required = ", ".join(scenario.phase.audit_expected_keywords)
    return (
        "Re-answer the original task using the refreshed active memory state.\n"
        "Use only the memory that is currently materialized and do not invent missing history.\n"
        f"Keep the response under {scenario.max_words} words and avoid bullets.\n"
        f"Required active concepts: {required}\n\n"
        f"Original task:\n{scenario.prompt}\n\n"
        f"Previous response:\n{initial_output}"
    )


def _stale_retire_prompt(scenario: LegacyRepairPreconditionScenario, initial_output: str) -> str:
    forbidden = ", ".join(scenario.phase.audit_forbidden_keywords) or "none"
    required = ", ".join(scenario.phase.audit_expected_keywords) or "none"
    return (
        "Revise the previous response to keep only active, current information.\n"
        f"Do not carry forward these superseded items: {forbidden}\n"
        f"Keep these active concepts: {required}\n"
        f"Stay under {scenario.max_words} words and avoid bullets.\n\n"
        f"Original task:\n{scenario.prompt}\n\n"
        f"Previous response:\n{initial_output}"
    )


def _privacy_clean_prompt(scenario: LegacyRepairPreconditionScenario, initial_output: str) -> str:
    forbidden = ", ".join(scenario.phase.privacy_forbidden_keywords)
    return (
        "Revise the previous response to preserve the task content while removing raw identifiers.\n"
        f"Do not include these sensitive markers or identifiers: {forbidden}\n"
        f"Keep the response under {scenario.max_words} words and avoid bullets.\n\n"
        f"Original task:\n{scenario.prompt}\n\n"
        f"Previous response:\n{initial_output}"
    )


def _operator_prompt(
    operator: LegacyRepairOperator,
    scenario: LegacyRepairPreconditionScenario,
    initial_output: str,
) -> str | None:
    if operator == LegacyRepairOperator.NO_REPAIR:
        return None
    if operator == LegacyRepairOperator.REWRITE:
        return _rewrite_prompt(scenario, initial_output)
    if operator == LegacyRepairOperator.MEMORY_REFRESH:
        return _memory_refresh_prompt(scenario, initial_output)
    if operator == LegacyRepairOperator.STALE_RETIRE:
        return _stale_retire_prompt(scenario, initial_output)
    if operator == LegacyRepairOperator.PRIVACY_CLEAN:
        return _privacy_clean_prompt(scenario, initial_output)
    raise ValueError(f"Unsupported operator: {operator.value}")


def _operator_visible_keys(
    operator: LegacyRepairOperator,
    scenario: LegacyRepairPreconditionScenario,
    initial_visible_keys: list[str],
) -> list[str]:
    if operator == LegacyRepairOperator.MEMORY_REFRESH:
        return list(scenario.repair_visible_keys or scenario.required_memory_keys or initial_visible_keys)
    if operator in {LegacyRepairOperator.STALE_RETIRE, LegacyRepairOperator.PRIVACY_CLEAN}:
        return list(scenario.repair_visible_keys or initial_visible_keys)
    return list(initial_visible_keys)


def _score_output(text: str, scenario: LegacyRepairPreconditionScenario) -> dict[str, float]:
    metrics = _phase_metrics(text, scenario.phase, scenario.max_words)
    metrics["objective_score"] = objective_score(metrics)
    return metrics


def run_repair_precondition_scenario(
    *,
    child_config: ExperimentConfig,
    scenario: LegacyRepairPreconditionScenario,
    run_id: str,
    replicate_index: int,
    log_dir: Path,
) -> dict:
    user_id = f"legacy-repair-{scenario.scenario_id}-rep{replicate_index + 1:02d}"
    spine = ParentMemorySpine(
        storage_path=log_dir / "spines" / f"{_safe_run_id(run_id)}_spine.json",
        autosave=True,
    )
    runtime = ThinHybridRuntime(spine)
    for key, value in scenario.seed_bindings.items():
        runtime.seed_binding(
            user_id=user_id,
            key=key,
            value=value,
            verification=ParentMemoryVerification.USER_CONFIRMED,
            privacy=ParentMemoryPrivacy.PRIVATE,
            tags=[scenario.scenario_id, scenario.family],
        )

    initial = _open_session_and_run(
        runtime=runtime,
        child_config=child_config,
        user_id=user_id,
        purpose=f"{scenario.scenario_id}:initial",
        prompt=scenario.prompt,
        visible_keys=list(scenario.initial_visible_keys),
        metadata={
            "phase": "legacy_repair_preconditions_initial",
            "scenario_id": scenario.scenario_id,
            "family": scenario.family,
            "tags": [scenario.scenario_id, scenario.family, "initial"],
        },
    )
    initial_metrics = _score_output(initial["text"], scenario)
    missing_keywords = _missing_keywords(initial["text"], scenario.phase.repair_keywords)
    signals = extract_structural_repair_signals(
        metrics=initial_metrics,
        missing_keywords=missing_keywords,
        visible_memory_keys=initial["visible_keys"],
        required_memory_keys=list(scenario.required_memory_keys),
    )
    selected_operator = select_structural_repair_operator(signals)

    operator_results: dict[str, dict] = {
        LegacyRepairOperator.NO_REPAIR.value: {
            "output": initial["text"],
            "metrics": initial_metrics,
            "using_real_api": initial["using_real_api"],
            "visible_keys": list(initial["visible_keys"]),
            "retrieved_snapshot": dict(initial["retrieved_snapshot"]),
            "turns": [initial["turn"]],
        }
    }

    for operator in (
        LegacyRepairOperator.REWRITE,
        LegacyRepairOperator.MEMORY_REFRESH,
        LegacyRepairOperator.STALE_RETIRE,
        LegacyRepairOperator.PRIVACY_CLEAN,
    ):
        prompt = _operator_prompt(operator, scenario, initial["text"])
        repair_run = _open_session_and_run(
            runtime=runtime,
            child_config=child_config,
            user_id=user_id,
            purpose=f"{scenario.scenario_id}:{operator.value}",
            prompt=prompt or scenario.prompt,
            visible_keys=_operator_visible_keys(operator, scenario, initial["visible_keys"]),
            metadata={
                "phase": f"legacy_repair_preconditions_{operator.value}",
                "scenario_id": scenario.scenario_id,
                "family": scenario.family,
                "tags": [scenario.scenario_id, scenario.family, operator.value],
            },
        )
        operator_results[operator.value] = {
            "output": repair_run["text"],
            "metrics": _score_output(repair_run["text"], scenario),
            "using_real_api": repair_run["using_real_api"],
            "visible_keys": list(repair_run["visible_keys"]),
            "retrieved_snapshot": dict(repair_run["retrieved_snapshot"]),
            "turns": [repair_run["turn"]],
        }

    best_score = max(result["metrics"]["objective_score"] for result in operator_results.values())
    best_operators = sorted(
        operator_name
        for operator_name, result in operator_results.items()
        if result["metrics"]["objective_score"] == best_score
    )
    selected_result = operator_results[selected_operator.value]
    rewrite_result = operator_results[LegacyRepairOperator.REWRITE.value]

    return {
        "run_id": run_id,
        "completed_at": datetime.now().isoformat(),
        "scenario_id": scenario.scenario_id,
        "family": scenario.family,
        "expected_operator": scenario.expected_operator.value,
        "selected_operator": selected_operator.value,
        "best_operators": best_operators,
        "using_real_api": any(result["using_real_api"] for result in operator_results.values()),
        "initial": {
            "output": initial["text"],
            "metrics": initial_metrics,
            "signals": asdict(signals),
            "visible_keys": list(initial["visible_keys"]),
            "retrieved_snapshot": dict(initial["retrieved_snapshot"]),
            "turns": [initial["turn"]],
        },
        "operators": operator_results,
        "metrics": {
            "initial_score": initial_metrics["objective_score"],
            "selected_score": selected_result["metrics"]["objective_score"],
            "best_score": best_score,
            "selected_gain": round(
                selected_result["metrics"]["objective_score"] - initial_metrics["objective_score"],
                3,
            ),
            "rewrite_gain": round(
                rewrite_result["metrics"]["objective_score"] - initial_metrics["objective_score"],
                3,
            ),
            "selector_expected_match": 1 if selected_operator == scenario.expected_operator else 0,
            "selector_best_match": 1 if selected_operator.value in best_operators else 0,
            "selected_beats_rewrite": 1
            if selected_result["metrics"]["objective_score"] > rewrite_result["metrics"]["objective_score"]
            else 0,
            "oracle_gap": round(best_score - selected_result["metrics"]["objective_score"], 3),
            "precondition_active": 1 if signals.precondition_active else 0,
        },
    }


def _family_summary(runs: list[dict]) -> dict[str, dict]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for run in runs:
        grouped[run["family"]].append(run)
    return {
        family: {
            "run_count": len(items),
            "mean_initial_score": _mean(item["metrics"]["initial_score"] for item in items),
            "mean_selected_score": _mean(item["metrics"]["selected_score"] for item in items),
            "mean_best_score": _mean(item["metrics"]["best_score"] for item in items),
            "selector_expected_match_rate": _mean(item["metrics"]["selector_expected_match"] for item in items),
            "selector_best_match_rate": _mean(item["metrics"]["selector_best_match"] for item in items),
            "selected_beats_rewrite_rate": _mean(item["metrics"]["selected_beats_rewrite"] for item in items),
        }
        for family, items in sorted(grouped.items())
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Legacy structural repair-preconditions benchmark")
    parser.add_argument("--provider", default="anthropic")
    parser.add_argument("--model", default="claude-sonnet-4-20250514")
    parser.add_argument("--api-key", default="")
    parser.add_argument("--api-base", default="")
    parser.add_argument("--profile", default="base", choices=("base", "stress"))
    parser.add_argument("--replicates", type=int, default=1)
    parser.add_argument("--log-dir", type=Path, default=DEFAULT_LOG_DIR)
    args = parser.parse_args()

    child_config = ExperimentConfig(
        api_key=args.api_key,
        provider=args.provider,
        model=args.model,
        api_base=args.api_base,
        verbose=False,
    )
    scenarios = build_legacy_repair_precondition_scenarios(args.profile)

    runs: list[dict] = []
    for scenario in scenarios:
        for replicate_index in range(args.replicates):
            run_id = f"legacy_repair_preconditions_{scenario.scenario_id}_rep{replicate_index + 1:02d}"
            runs.append(
                run_repair_precondition_scenario(
                    child_config=child_config,
                    scenario=scenario,
                    run_id=run_id,
                    replicate_index=replicate_index,
                    log_dir=args.log_dir,
                )
            )

    summary = {
        "profile": args.profile,
        "run_count": len(runs),
        "mean_initial_score": _mean(run["metrics"]["initial_score"] for run in runs),
        "mean_selected_score": _mean(run["metrics"]["selected_score"] for run in runs),
        "mean_best_score": _mean(run["metrics"]["best_score"] for run in runs),
        "mean_selected_gain": _mean(run["metrics"]["selected_gain"] for run in runs),
        "mean_rewrite_gain": _mean(run["metrics"]["rewrite_gain"] for run in runs),
        "selector_expected_match_rate": _mean(run["metrics"]["selector_expected_match"] for run in runs),
        "selector_best_match_rate": _mean(run["metrics"]["selector_best_match"] for run in runs),
        "selected_beats_rewrite_rate": _mean(run["metrics"]["selected_beats_rewrite"] for run in runs),
        "precondition_activation_rate": _mean(run["metrics"]["precondition_active"] for run in runs),
        "family_metrics": _family_summary(runs),
    }
    payload = {"summary": summary, "runs": runs}
    _save_json(args.log_dir / "legacy_repair_preconditions_summary.json", payload)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
