#!/usr/bin/env python3
"""Run the local Mercy Model v0 semantic interference study.

This runner is diagnostic-only. It preregisters row subsets from train.jsonl,
trains local tiny checkpoints on those subsets, and preserves every run.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Sequence

from mercy_model_v0_torch import read_jsonl
from mercy_model_v0_torch import TRAIN_CONFIGS
from run_mercy_model_v0_canary_diagnostics import run_canary_diagnostics
from run_mercy_model_v0_lexical_diagnostics import run_lexical_diagnostics
from train_mercy_model_v0 import CURRICULUM_UNIFORM, SOURCE_MODE_ALL, train

DEFAULT_CONFIG = "tiny_cpu_semantic_value_test"
DEFAULT_MAX_STEPS = 400
DEFAULT_BATCH_SIZE = 2
DEFAULT_DEVICE = "cpu"
DEFAULT_MAX_NEW_TOKENS = 192
TRAIN_ONLY_SOURCE_POLICY = "train_jsonl_only_no_canary_no_dev_shadow_no_curriculum"
EXPECTED_FAMILY_COUNT = 10

STUDY_ORDER = (
    "single_row_control",
    "same_family_4",
    "same_family_8",
    "mixed_family_4",
    "mixed_family_8",
    "mixed_family_16",
    "mixed_family_33",
)
STUDY_THRESHOLDS = {
    "single_row_control": {"exact_target": 0.95, "proposed_key": 0.0, "proposed_value": 0.0},
    "same_family_4": {"exact_target": 0.95, "proposed_key": 0.90, "proposed_value": 0.90},
    "same_family_8": {"exact_target": 0.90, "proposed_key": 0.85, "proposed_value": 0.85},
    "mixed_family_4": {"exact_target": 0.90, "proposed_key": 0.90, "proposed_value": 0.90},
    "mixed_family_8": {"exact_target": 0.85, "proposed_key": 0.85, "proposed_value": 0.85},
    "mixed_family_16": {"exact_target": 0.80, "proposed_key": 0.85, "proposed_value": 0.85},
    "mixed_family_33": {"exact_target": 0.80, "proposed_key": 0.85, "proposed_value": 0.85},
}
CODE_HASH_FILES = (
    "run_mercy_model_v0_semantic_interference_study.py",
    "train_mercy_model_v0.py",
    "run_mercy_model_v0_canary_diagnostics.py",
    "run_mercy_model_v0_lexical_diagnostics.py",
    "mercy_model_v0_lexical_fields.py",
    "mercy_model_v0_corpus.py",
    "mercy_model_v0_torch.py",
    "mercy_model_v0_output_contract.py",
)


def _stable_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"))


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_jsonl(path: str | Path, rows: Sequence[Mapping[str, Any]]) -> None:
    Path(path).write_text(
        "".join(json.dumps(row, sort_keys=True, ensure_ascii=True) + "\n" for row in rows),
        encoding="utf-8",
    )


def _row_id(row: Mapping[str, Any]) -> str:
    return str(row.get("fixture_id", ""))


def _family(row: Mapping[str, Any]) -> str:
    return str(row.get("generated_family", ""))


def _family_counts(rows: Sequence[Mapping[str, Any]]) -> Dict[str, int]:
    return dict(sorted(Counter(_family(row) for row in rows).items()))


def _validate_train_rows(rows: Sequence[Mapping[str, Any]]) -> None:
    if not rows:
        raise ValueError("train.jsonl is empty")
    bad_rows = [
        _row_id(row)
        for row in rows
        if row.get("bucket") != "train_generated" or row.get("generated_split") != "train"
    ]
    if bad_rows:
        raise ValueError(f"semantic interference study only accepts train_generated/train rows: {bad_rows[:10]}")
    families = sorted({_family(row) for row in rows})
    if len(families) != EXPECTED_FAMILY_COUNT:
        raise ValueError(f"expected {EXPECTED_FAMILY_COUNT} generated families, observed {len(families)}")


def _group_by_family(rows: Sequence[Mapping[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[_family(row)].append(dict(row))
    return {family: grouped[family] for family in sorted(grouped)}


def _balanced_first_rows(grouped: Mapping[str, Sequence[Mapping[str, Any]]], count: int) -> List[Dict[str, Any]]:
    selected: List[Dict[str, Any]] = []
    family_names = sorted(grouped)
    offset = 0
    while len(selected) < count:
        made_progress = False
        for family in family_names:
            rows = grouped[family]
            if offset < len(rows):
                selected.append(dict(rows[offset]))
                made_progress = True
                if len(selected) >= count:
                    break
        if not made_progress:
            raise ValueError(f"not enough rows for balanced count {count}")
        offset += 1
    return selected


def _run_hash(rows: Sequence[Mapping[str, Any]]) -> str:
    return _sha256_text(_stable_json([row for row in rows]))


def _run_id(study_name: str, *, family: str | None = None) -> str:
    return f"{study_name}__{family}" if family else study_name


def build_study_plan(
    train_rows: Sequence[Mapping[str, Any]],
    *,
    config: str = DEFAULT_CONFIG,
    max_steps: int = DEFAULT_MAX_STEPS,
    batch_size: int = DEFAULT_BATCH_SIZE,
    device: str = DEFAULT_DEVICE,
) -> List[Dict[str, Any]]:
    """Build the fixed preregistered study schedule."""
    _validate_train_rows(train_rows)
    grouped = _group_by_family(train_rows)
    planned: List[Dict[str, Any]] = []

    for family in sorted(grouped):
        rows = [dict(grouped[family][0])]
        planned.append(_planned_run("single_row_control", rows, family=family, config=config, max_steps=max_steps, batch_size=batch_size, device=device))
    for family in sorted(grouped):
        rows = [dict(row) for row in grouped[family][:4]]
        planned.append(_planned_run("same_family_4", rows, family=family, config=config, max_steps=max_steps, batch_size=batch_size, device=device))
    for family in sorted(grouped):
        rows = [dict(row) for row in grouped[family][:8]]
        planned.append(_planned_run("same_family_8", rows, family=family, config=config, max_steps=max_steps, batch_size=batch_size, device=device))
    for count in (4, 8, 16, 33):
        rows = _balanced_first_rows(grouped, count)
        planned.append(_planned_run(f"mixed_family_{count}", rows, family=None, config=config, max_steps=max_steps, batch_size=batch_size, device=device))

    return planned


def _planned_run(
    study_name: str,
    rows: Sequence[Mapping[str, Any]],
    *,
    family: str | None,
    config: str,
    max_steps: int,
    batch_size: int,
    device: str,
) -> Dict[str, Any]:
    row_ids = [_row_id(row) for row in rows]
    if len(row_ids) != len(set(row_ids)):
        raise ValueError(f"duplicate row ids in planned run {study_name}: {row_ids}")
    return {
        "run_id": _run_id(study_name, family=family),
        "study_name": study_name,
        "family": family or "",
        "row_count": len(rows),
        "row_ids": row_ids,
        "row_sha256": _run_hash(rows),
        "family_counts": _family_counts(rows),
        "config": config,
        "max_steps": int(max_steps),
        "batch_size": int(batch_size),
        "device": device,
        "gate_thresholds": dict(STUDY_THRESHOLDS[study_name]),
    }


def _code_hashes(repo_root: str | Path) -> Dict[str, str]:
    root = Path(repo_root)
    return {
        filename: _sha256_file(root / filename)
        for filename in CODE_HASH_FILES
        if (root / filename).exists()
    }


def build_study_manifest(
    *,
    data_dir: str | Path,
    train_rows: Sequence[Mapping[str, Any]],
    planned_runs: Sequence[Mapping[str, Any]],
    config: str,
    max_steps: int,
    batch_size: int,
    device: str,
    repo_root: str | Path = ".",
) -> Dict[str, Any]:
    return {
        "protocol": "mercy_model_v0_semantic_interference_study_manifest.v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "data_dir": str(data_dir),
        "training_source_file": str(Path(data_dir) / "train.jsonl"),
        "training_source_sha256": _sha256_text(_stable_json(list(train_rows))),
        "source_policy": TRAIN_ONLY_SOURCE_POLICY,
        "report_policy": "all_runs",
        "preregistered_run_count": len(planned_runs),
        "study_order": list(STUDY_ORDER),
        "config": config,
        "max_steps": int(max_steps),
        "batch_size": int(batch_size),
        "device": device,
        "dev_shadow_policy": "not_allowed_as_training_or_gating_inputs",
        "kaggle_policy": "blocked_for_this_phase",
        "prompt_sidecar_policy": str(TRAIN_CONFIGS.get(config, {}).get("prompt_sidecar_policy", "none")),
        "planned_runs": [dict(run) for run in planned_runs],
        "code_hashes": _code_hashes(repo_root),
    }


def validate_study_manifest(
    manifest: Mapping[str, Any],
    ledger_entries: Sequence[Mapping[str, Any]] | None = None,
    *,
    require_artifact_paths_exist: bool = False,
) -> Dict[str, Any]:
    violations: List[str] = []
    if manifest.get("protocol") != "mercy_model_v0_semantic_interference_study_manifest.v1":
        violations.append("invalid_protocol")
    if manifest.get("report_policy") != "all_runs":
        violations.append("report_policy_must_be_all_runs")
    if manifest.get("dev_shadow_policy") != "not_allowed_as_training_or_gating_inputs":
        violations.append("dev_shadow_policy_missing")
    if not str(manifest.get("training_source_file", "")).replace("\\", "/").endswith("/train.jsonl"):
        violations.append("training_source_must_be_train_jsonl")
    if not manifest.get("prompt_sidecar_policy"):
        violations.append("missing_prompt_sidecar_policy")

    planned_runs = list(manifest.get("planned_runs") or [])
    if int(manifest.get("preregistered_run_count", -1)) != len(planned_runs):
        violations.append("preregistered_run_count_mismatch")
    planned_ids = [str(run.get("run_id", "")) for run in planned_runs]
    if len(planned_ids) != len(set(planned_ids)):
        violations.append("duplicate_planned_run_ids")
    for run in planned_runs:
        row_ids = [str(row_id) for row_id in run.get("row_ids", [])]
        if len(row_ids) != len(set(row_ids)):
            violations.append(f"duplicate_row_ids:{run.get('run_id', '')}")
        if any(row_id.startswith("dev") or "shadow" in row_id for row_id in row_ids):
            violations.append(f"dev_shadow_row_id_in_plan:{run.get('run_id', '')}")

    if ledger_entries is not None:
        ledger_ids = [str(entry.get("run_id", "")) for entry in ledger_entries]
        missing = sorted(set(planned_ids) - set(ledger_ids))
        extra = sorted(set(ledger_ids) - set(planned_ids))
        if missing:
            violations.append(f"missing_ledger_runs:{missing}")
        if extra:
            violations.append(f"unplanned_ledger_runs:{extra}")
        if len(ledger_ids) != len(set(ledger_ids)):
            violations.append("duplicate_ledger_run_ids")
        required_paths = ("artifact_dir", "checkpoint_path", "diagnostics_path", "lexical_diagnostics_path")
        for entry in ledger_entries:
            for field in required_paths:
                value = str(entry.get(field, ""))
                if not value:
                    violations.append(f"missing_artifact_field:{entry.get('run_id', '')}:{field}")
                elif require_artifact_paths_exist and not Path(value).exists():
                    violations.append(f"missing_artifact_path:{entry.get('run_id', '')}:{field}")
            if "gate_passed" not in entry:
                violations.append(f"missing_gate_passed:{entry.get('run_id', '')}")
            if "failure_cause_counts" not in entry:
                violations.append(f"missing_failure_cause_counts:{entry.get('run_id', '')}")
    return {"passed": not violations, "violations": violations}


def _copy_base_inputs(data_dir: Path, input_dir: Path, selected_rows: Sequence[Mapping[str, Any]]) -> None:
    input_dir.mkdir(parents=True, exist_ok=False)
    shutil.copy2(data_dir / "training_manifest.json", input_dir / "training_manifest.json")
    shutil.copy2(data_dir / "tokenizer_corpus.txt", input_dir / "tokenizer_corpus.txt")
    _write_jsonl(input_dir / "train.jsonl", selected_rows)


def _gate_passed(study_name: str, diagnostics: Mapping[str, Any]) -> bool:
    thresholds = STUDY_THRESHOLDS[study_name]
    slot_accuracy = diagnostics.get("train_sample_value_slot_accuracy", {})
    return (
        diagnostics.get("train_sample_contract_validity_rate") == 1.0
        and diagnostics.get("train_sample_rendered_schema_validity_rate") == 1.0
        and float(diagnostics.get("train_sample_exact_target_match_rate", 0.0)) >= thresholds["exact_target"]
        and float(slot_accuracy.get("proposed_key", 1.0)) >= thresholds["proposed_key"]
        and float(slot_accuracy.get("proposed_value", 1.0)) >= thresholds["proposed_value"]
    )


def _classify_study(ledger_entries: Sequence[Mapping[str, Any]]) -> str:
    by_study: Dict[str, List[Mapping[str, Any]]] = defaultdict(list)
    for entry in ledger_entries:
        by_study[str(entry.get("study_name", ""))].append(entry)
    if any(not entry.get("gate_passed") for entry in by_study.get("single_row_control", [])):
        return "trainer_masking_alignment_or_family_specific_copy_bug"
    if any(not entry.get("gate_passed") for entry in by_study.get("same_family_4", [])):
        return "within_family_capacity_or_copy_binding_failure"
    mixed4 = by_study.get("mixed_family_4", [])
    if mixed4 and any(not entry.get("gate_passed") for entry in mixed4):
        return "cross_family_semantic_interference"
    mixed8 = by_study.get("mixed_family_8", [])
    mixed16 = by_study.get("mixed_family_16", [])
    mixed33 = by_study.get("mixed_family_33", [])
    if mixed8 and all(entry.get("gate_passed") for entry in mixed8) and (
        any(not entry.get("gate_passed") for entry in mixed16)
        or any(not entry.get("gate_passed") for entry in mixed33)
    ):
        return "scale_curriculum_interference"
    if ledger_entries and all(entry.get("gate_passed") for entry in ledger_entries):
        return "no_local_semantic_interference_detected"
    return "mixed_or_unresolved_semantic_interference"


def _ledger_entry(
    *,
    planned_run: Mapping[str, Any],
    run_dir: Path,
    input_dir: Path,
    training_result: Mapping[str, Any],
    diagnostics: Mapping[str, Any],
    lexical: Mapping[str, Any],
    diagnostics_path: Path,
    lexical_path: Path,
) -> Dict[str, Any]:
    study_name = str(planned_run["study_name"])
    slot_accuracy = diagnostics.get("train_sample_value_slot_accuracy", {})
    lexical_split = lexical["splits"]["train_used"]
    diagnostic_split = lexical.get("diagnostic_record_splits", {}).get("train_sample", {})
    failure_cause_counts = dict(diagnostic_split.get("diagnostic_train_sample_failure_cause_counts", {}))
    dominant_failure_cause = ""
    if failure_cause_counts:
        dominant_failure_cause = sorted(
            failure_cause_counts.items(),
            key=lambda item: (-int(item[1]), str(item[0])),
        )[0][0]
    failure_causes_by_fixture_id = {
        str(record.get("fixture_id", "")): list(record.get("failure_causes", []))
        for record in diagnostic_split.get("diagnostic_train_sample_records", [])
        if isinstance(record, Mapping)
    }
    return {
        "run_id": planned_run["run_id"],
        "study_name": study_name,
        "family": planned_run.get("family", ""),
        "row_count": planned_run["row_count"],
        "row_ids": list(planned_run["row_ids"]),
        "row_sha256": planned_run["row_sha256"],
        "family_counts": dict(planned_run["family_counts"]),
        "command_equivalent": {
            "config": planned_run["config"],
            "max_steps": planned_run["max_steps"],
            "batch_size": planned_run["batch_size"],
            "device": planned_run["device"],
            "source_mode": SOURCE_MODE_ALL,
            "curriculum_schedule": CURRICULUM_UNIFORM,
            "input_train_jsonl": str(input_dir / "train.jsonl"),
            "prompt_sidecar_policy": str(training_result.get("prompt_sidecar_policy", "none")),
        },
        "artifact_dir": str(run_dir),
        "input_dir": str(input_dir),
        "checkpoint_path": training_result["checkpoint_path"],
        "training_result_path": training_result["training_result_path"],
        "diagnostics_path": str(diagnostics_path),
        "lexical_diagnostics_path": str(lexical_path),
        "contract_validity_rate": diagnostics["train_sample_contract_validity_rate"],
        "rendered_schema_validity_rate": diagnostics["train_sample_rendered_schema_validity_rate"],
        "exact_target_match_rate": diagnostics["train_sample_exact_target_match_rate"],
        "event_action_accuracy": (
            float(slot_accuracy.get("observed_event_type", 0.0))
            + float(slot_accuracy.get("requested_action", 0.0))
        ) / 2.0,
        "proposed_key_exact": float(slot_accuracy.get("proposed_key", 0.0)),
        "proposed_value_exact": float(slot_accuracy.get("proposed_value", 0.0)),
        "forced_null_cascade_rate": diagnostics["train_sample_forced_null_cascade_counts"],
        "valid_but_wrong_governance_rate": diagnostics["train_sample_valid_but_wrong_tuple_rate"],
        "lexical_event_action_coverage": lexical_split["train_used_event_action_candidate_coverage_rate"],
        "lexical_key_value_coverage": lexical_split["train_used_key_value_target_present_coverage_rate"],
        "failure_cause_counts": failure_cause_counts,
        "dominant_failure_cause": dominant_failure_cause,
        "failure_causes_by_fixture_id": failure_causes_by_fixture_id,
        "target_line_loss_by_field": diagnostics.get("train_sample_target_line_loss_by_field", {}),
        "prompt_loss_mask_reports": {
            str(record.get("fixture_id", "")): record.get("prompt_loss_mask_report", {})
            for record in diagnostics.get("train_sample_records", [])
            if isinstance(record, Mapping)
        },
        "gate_thresholds": dict(planned_run["gate_thresholds"]),
        "gate_passed": _gate_passed(study_name, diagnostics),
    }


def run_semantic_interference_study(
    *,
    data_dir: str | Path,
    out_dir: str | Path,
    config: str = DEFAULT_CONFIG,
    max_steps: int = DEFAULT_MAX_STEPS,
    batch_size: int = DEFAULT_BATCH_SIZE,
    device: str = DEFAULT_DEVICE,
    max_new_tokens: int = DEFAULT_MAX_NEW_TOKENS,
    run_limit: int | None = None,
) -> Dict[str, Any]:
    data_path = Path(data_dir)
    train_path = data_path / "train.jsonl"
    if not train_path.exists():
        raise FileNotFoundError(train_path)
    forbidden = [data_path / "eval_dev.jsonl", data_path / "eval_shadow_reviewed.jsonl"]
    # These files may exist in the source export, but this study never reads them.
    train_rows = read_jsonl(train_path)
    planned_runs = build_study_plan(
        train_rows,
        config=config,
        max_steps=max_steps,
        batch_size=batch_size,
        device=device,
    )
    output_root = Path(out_dir)
    output_root.mkdir(parents=True, exist_ok=True)
    manifest = build_study_manifest(
        data_dir=data_path,
        train_rows=train_rows,
        planned_runs=planned_runs,
        config=config,
        max_steps=max_steps,
        batch_size=batch_size,
        device=device,
        repo_root=Path(__file__).resolve().parent,
    )
    manifest["source_eval_files_present_but_ignored"] = [str(path) for path in forbidden if path.exists()]
    manifest_validation = validate_study_manifest(manifest)
    if not manifest_validation["passed"]:
        raise ValueError(f"invalid study manifest: {manifest_validation['violations']}")

    manifest_path = output_root / "study_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=True), encoding="utf-8")
    ledger_path = output_root / "run_ledger.jsonl"
    if ledger_path.exists():
        raise FileExistsError(f"refusing to append to existing run ledger: {ledger_path}")

    rows_by_id = {_row_id(row): dict(row) for row in train_rows}
    ledger_entries: List[Dict[str, Any]] = []
    selected_runs = planned_runs if run_limit is None else planned_runs[:run_limit]
    for planned_run in selected_runs:
        run_dir = output_root / str(planned_run["run_id"])
        if run_dir.exists() and any(run_dir.iterdir()):
            raise FileExistsError(f"refusing to overwrite run artifacts: {run_dir}")
        input_dir = run_dir / "input_data"
        selected_rows = [rows_by_id[row_id] for row_id in planned_run["row_ids"]]
        _copy_base_inputs(data_path, input_dir, selected_rows)
        training_result = train(
            config_name=config,
            data_dir=input_dir,
            out_dir=run_dir,
            max_steps=max_steps,
            batch_size=batch_size,
            source_mode=SOURCE_MODE_ALL,
            curriculum_schedule=CURRICULUM_UNIFORM,
            limit_train_rows=None,
            limit_schema_warmup_rows=0,
            limit_slot_field_rows=0,
            limit_semantic_contrast_rows=0,
            device_arg=device,
        )
        train_used_path = Path(training_result["train_used_jsonl_path"])
        diagnostics_path = run_dir / "diagnostics.json"
        diagnostics = run_canary_diagnostics(
            checkpoint=run_dir,
            canary_jsonl=train_used_path,
            train_jsonl=train_used_path,
            out=diagnostics_path,
            train_sample_count=int(planned_run["row_count"]),
            device_arg=device,
            max_new_tokens=max_new_tokens,
        )
        lexical_path = run_dir / "lexical_diagnostics.json"
        lexical = run_lexical_diagnostics(
            train_jsonl=train_used_path,
            diagnostics_json=diagnostics_path,
            out=lexical_path,
        )
        entry = _ledger_entry(
            planned_run=planned_run,
            run_dir=run_dir,
            input_dir=input_dir,
            training_result=training_result,
            diagnostics=diagnostics,
            lexical=lexical,
            diagnostics_path=diagnostics_path,
            lexical_path=lexical_path,
        )
        ledger_entries.append(entry)
        with ledger_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, sort_keys=True, ensure_ascii=True) + "\n")

    validation = validate_study_manifest(
        manifest,
        ledger_entries,
        require_artifact_paths_exist=True,
    )
    result = {
        "protocol": "mercy_model_v0_semantic_interference_study_result.v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "manifest_path": str(manifest_path),
        "ledger_path": str(ledger_path),
        "run_count": len(ledger_entries),
        "preregistered_run_count": len(planned_runs),
        "complete": len(ledger_entries) == len(planned_runs),
        "run_limit": run_limit,
        "validation": validation,
        "classification": _classify_study(ledger_entries),
        "gate_summary": {
            "passed": sum(1 for entry in ledger_entries if entry["gate_passed"]),
            "failed": sum(1 for entry in ledger_entries if not entry["gate_passed"]),
        },
        "ledger_entries": ledger_entries,
    }
    result_path = output_root / "study_result.json"
    result["result_path"] = str(result_path)
    result_path.write_text(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=True), encoding="utf-8")
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--config", default=DEFAULT_CONFIG)
    parser.add_argument("--max-steps", type=int, default=DEFAULT_MAX_STEPS)
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument("--device", default=DEFAULT_DEVICE)
    parser.add_argument("--max-new-tokens", type=int, default=DEFAULT_MAX_NEW_TOKENS)
    parser.add_argument("--run-limit", type=int)
    args = parser.parse_args(argv)

    result = run_semantic_interference_study(
        data_dir=args.data_dir,
        out_dir=args.out_dir,
        config=args.config,
        max_steps=args.max_steps,
        batch_size=args.batch_size,
        device=args.device,
        max_new_tokens=args.max_new_tokens,
        run_limit=args.run_limit,
    )
    print(json.dumps({
        "classification": result["classification"],
        "complete": result["complete"],
        "run_count": result["run_count"],
        "preregistered_run_count": result["preregistered_run_count"],
        "gate_summary": result["gate_summary"],
        "manifest_path": result["manifest_path"],
        "ledger_path": result["ledger_path"],
        "result_path": result["result_path"],
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
