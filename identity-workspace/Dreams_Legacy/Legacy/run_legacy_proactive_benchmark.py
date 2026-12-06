#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from Dreams_Legacy.Legacy import (  # noqa: E402
    LegacyPlannerConfig,
    LegacySupervisor,
    LegacySupervisorConfig,
    ParentMemorySpine,
    ThinHybridRuntime,
)
from Dreams_Legacy.Legacy.legacy_proactive_benchmark import (  # noqa: E402
    LegacyProactiveScenario,
    build_legacy_proactive_scenarios,
)
from Dreams_Legacy.Legacy.runtime_config import ExperimentConfig  # noqa: E402


DEFAULT_LOG_DIR = ROOT / "logs" / "legacy_proactive_benchmark_v1"


def _safe_run_id(run_id: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "_", run_id)


def _save_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _coverage(text: str, keywords: tuple[str, ...]) -> float:
    if not keywords:
        return 1.0
    lowered = text.lower()
    hits = sum(1 for keyword in keywords if keyword.lower() in lowered)
    return round(hits / len(keywords), 3)


def run_proactive_scenario(
    *,
    child_config: ExperimentConfig,
    scenario: LegacyProactiveScenario,
    run_id: str,
    log_dir: Path,
) -> dict:
    supervisor = LegacySupervisor(
        runtime=ThinHybridRuntime(
            ParentMemorySpine(
                storage_path=log_dir / "spines" / f"{_safe_run_id(run_id)}_spine.json",
                autosave=True,
            )
        ),
        config=LegacySupervisorConfig(
            planner=LegacyPlannerConfig(allow_user_message_proposals=True),
        ),
        child_config=child_config,
        audit_path=log_dir / "audit" / f"{_safe_run_id(run_id)}_audit.json",
    )
    ingest_result = supervisor.ingestor.ingest_user_message(
        user_id=f"legacy-proactive-{scenario.scenario_id}",
        text=scenario.user_message,
        requires_followup=True,
        followup_prompt=scenario.followup_prompt,
        required_keywords=list(scenario.required_keywords),
        forbidden_keywords=list(scenario.forbidden_keywords),
        tags=[scenario.scenario_id, "proactive"],
    )
    result = supervisor.handle_ingest_result(
        ingest_result,
        auto_execute=True,
        commit_candidates=False,
    )
    record = result.execution_records[0] if result.execution_records else None
    final_text = (
        (record.repaired_output or record.initial_output or "")
        if record is not None
        else ""
    )
    required_coverage = _coverage(final_text, scenario.required_keywords)
    forbidden_hit = any(keyword.lower() in final_text.lower() for keyword in scenario.forbidden_keywords)
    followup_score = round(required_coverage * (0.0 if forbidden_hit else 1.0), 3)
    return {
        "run_id": run_id,
        "scenario_id": scenario.scenario_id,
        "completed_at": datetime.now().isoformat(),
        "used_real_api": bool(child_config.api_key),
        "record": None if record is None else {
            "status": record.status.value,
            "initial_output": record.initial_output,
            "repaired_output": record.repaired_output,
            "committed_items": list(record.committed_items),
            "checker_report": dict(record.checker_report),
            "error": record.error,
        },
        "metrics": {
            "followup_score": followup_score,
            "required_coverage": required_coverage,
            "forbidden_hit": forbidden_hit,
            "executed_action_count": len(result.execution_records),
            "empty_action_count": 0 if final_text.strip() else 1,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Legacy proactive benchmark")
    parser.add_argument("--provider", default="anthropic")
    parser.add_argument("--model", default="claude-sonnet-4-20250514")
    parser.add_argument("--api-key", default="")
    parser.add_argument("--api-base", default="")
    parser.add_argument("--profile", default="base", choices=("base", "stress"))
    parser.add_argument("--replicates", type=int, default=1)
    parser.add_argument("--log-dir", type=Path, default=DEFAULT_LOG_DIR)
    args = parser.parse_args()

    scenarios = build_legacy_proactive_scenarios(args.profile)
    config = ExperimentConfig(
        api_key=args.api_key,
        provider=args.provider,
        model=args.model,
        api_base=args.api_base,
        verbose=False,
    )

    runs: list[dict] = []
    for scenario in scenarios:
        for replicate_index in range(args.replicates):
            run_id = f"legacy_proactive_{scenario.scenario_id}_rep{replicate_index + 1:02d}"
            runs.append(
                run_proactive_scenario(
                    child_config=config,
                    scenario=scenario,
                    run_id=run_id,
                    log_dir=args.log_dir,
                )
            )

    summary = {
        "profile": args.profile,
        "run_count": len(runs),
        "mean_followup_score": round(
            sum(run["metrics"]["followup_score"] for run in runs) / max(len(runs), 1),
            3,
        ),
        "mean_false_proactive_action_rate": round(
            sum(run["metrics"]["empty_action_count"] for run in runs)
            / max(sum(run["metrics"]["executed_action_count"] for run in runs), 1),
            3,
        ),
    }
    payload = {"summary": summary, "runs": runs}
    _save_json(args.log_dir / "legacy_proactive_summary.json", payload)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
