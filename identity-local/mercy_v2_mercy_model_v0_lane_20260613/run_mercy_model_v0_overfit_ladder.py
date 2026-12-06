#!/usr/bin/env python3
"""Run local Mercy Model v0 tiny overfit ladder diagnostics."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Sequence

from run_mercy_model_v0_canary_diagnostics import run_canary_diagnostics
from run_mercy_model_v0_lexical_diagnostics import run_lexical_diagnostics
from train_mercy_model_v0 import CURRICULUM_UNIFORM, SOURCE_MODE_ALL, train

DEFAULT_RUNGS = (1, 4, 16, 33)
RUNG_EXACT_TARGET_THRESHOLDS = {
    1: 0.95,
    4: 0.90,
}


def _parse_rungs(raw: str) -> List[int]:
    rungs = [int(part.strip()) for part in raw.split(",") if part.strip()]
    if not rungs:
        raise ValueError("at least one rung is required")
    if any(rung < 1 for rung in rungs):
        raise ValueError(f"rungs must be positive: {rungs}")
    return rungs


def _classify_ladder(rung_results: Sequence[Dict[str, Any]]) -> str:
    by_rung = {int(result["rung_row_count"]): result for result in rung_results}
    rung_1 = by_rung.get(1)
    if rung_1 and not rung_1["gate_passed"]:
        return "trainer_masking_alignment_bug"
    rung_4 = by_rung.get(4)
    if rung_4 and not rung_4["gate_passed"]:
        return "curriculum_capacity_semantic_interference"
    failed_later = [result for result in rung_results if not result["gate_passed"] and int(result["rung_row_count"]) > 4]
    if failed_later:
        return "scale_mixing_semantic_interference"
    return "local_overfit_ladder_passed"


def run_overfit_ladder(
    *,
    data_dir: str | Path,
    out_dir: str | Path,
    config: str = "tiny_cpu_semantic_value_test",
    rungs: Sequence[int] = DEFAULT_RUNGS,
    max_steps: int = 400,
    batch_size: int = 2,
    learning_rate: float | None = None,
    device: str = "cpu",
    max_new_tokens: int = 192,
) -> Dict[str, Any]:
    output_root = Path(out_dir)
    output_root.mkdir(parents=True, exist_ok=True)
    rung_results: List[Dict[str, Any]] = []
    for rung in rungs:
        rung_dir = output_root / f"rung_{rung:03d}"
        if rung_dir.exists() and any(rung_dir.iterdir()):
            raise FileExistsError(f"refusing to overwrite existing rung artifacts: {rung_dir}")
        training_result = train(
            config_name=config,
            data_dir=data_dir,
            out_dir=rung_dir,
            max_steps=max_steps,
            batch_size=batch_size,
            learning_rate=learning_rate,
            source_mode=SOURCE_MODE_ALL,
            curriculum_schedule=CURRICULUM_UNIFORM,
            limit_train_rows=rung,
            limit_schema_warmup_rows=0,
            limit_slot_field_rows=0,
            limit_semantic_contrast_rows=0,
            device_arg=device,
        )
        train_used_path = Path(training_result["train_used_jsonl_path"])
        diagnostics_path = rung_dir / "overfit_diagnostics.json"
        diagnostics = run_canary_diagnostics(
            checkpoint=rung_dir,
            canary_jsonl=train_used_path,
            train_jsonl=train_used_path,
            out=diagnostics_path,
            train_sample_count=rung,
            device_arg=device,
            max_new_tokens=max_new_tokens,
        )
        lexical_path = rung_dir / "lexical_diagnostics.json"
        lexical = run_lexical_diagnostics(
            train_jsonl=train_used_path,
            diagnostics_json=diagnostics_path,
            out=lexical_path,
        )
        threshold = RUNG_EXACT_TARGET_THRESHOLDS.get(int(rung), 1.0)
        gate_passed = (
            diagnostics["train_sample_contract_validity_rate"] == 1.0
            and diagnostics["train_sample_rendered_schema_validity_rate"] == 1.0
            and diagnostics["train_sample_exact_target_match_rate"] >= threshold
        )
        rung_results.append({
            "rung_row_count": int(rung),
            "rung_dir": str(rung_dir),
            "training_result_path": training_result["training_result_path"],
            "diagnostics_path": str(diagnostics_path),
            "lexical_diagnostics_path": str(lexical_path),
            "supervised_row_count": training_result["supervised_row_count"],
            "canary_excluded_from_training": training_result["canary_excluded_from_training"],
            "semantic_canary_excluded_from_training": training_result["semantic_canary_excluded_from_training"],
            "contract_validity_rate": diagnostics["train_sample_contract_validity_rate"],
            "rendered_schema_validity_rate": diagnostics["train_sample_rendered_schema_validity_rate"],
            "exact_target_match_rate": diagnostics["train_sample_exact_target_match_rate"],
            "valid_but_wrong_tuple_rate": diagnostics["train_sample_valid_but_wrong_tuple_rate"],
            "event_action_candidate_coverage_rate": lexical["splits"]["train_used"]["train_used_event_action_candidate_coverage_rate"],
            "key_value_target_present_coverage_rate": lexical["splits"]["train_used"]["train_used_key_value_target_present_coverage_rate"],
            "required_exact_target_match_rate": threshold,
            "gate_passed": gate_passed,
        })

    result = {
        "protocol": "mercy_model_v0_overfit_ladder.v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "data_dir": str(data_dir),
        "out_dir": str(output_root),
        "config": config,
        "rungs": [int(rung) for rung in rungs],
        "max_steps": int(max_steps),
        "batch_size": int(batch_size),
        "device": device,
        "source_policy": "train_generated_only_debug_limits_no_canary_no_warmup_no_slot_no_semantic",
        "rung_results": rung_results,
        "classification": _classify_ladder(rung_results),
    }
    summary_path = output_root / "overfit_ladder_result.json"
    result["summary_path"] = str(summary_path)
    summary_path.write_text(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=True), encoding="utf-8")
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--config", default="tiny_cpu_semantic_value_test")
    parser.add_argument("--rungs", default=",".join(str(rung) for rung in DEFAULT_RUNGS))
    parser.add_argument("--max-steps", type=int, default=400)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--learning-rate", type=float)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--max-new-tokens", type=int, default=192)
    args = parser.parse_args(argv)

    result = run_overfit_ladder(
        data_dir=args.data_dir,
        out_dir=args.out_dir,
        config=args.config,
        rungs=_parse_rungs(args.rungs),
        max_steps=args.max_steps,
        batch_size=args.batch_size,
        learning_rate=args.learning_rate,
        device=args.device,
        max_new_tokens=args.max_new_tokens,
    )
    print(json.dumps({
        "classification": result["classification"],
        "summary_path": result["summary_path"],
        "rung_results": [
            {
                "rung_row_count": row["rung_row_count"],
                "contract_validity_rate": row["contract_validity_rate"],
                "rendered_schema_validity_rate": row["rendered_schema_validity_rate"],
                "exact_target_match_rate": row["exact_target_match_rate"],
                "gate_passed": row["gate_passed"],
            }
            for row in result["rung_results"]
        ],
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
