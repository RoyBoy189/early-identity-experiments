#!/usr/bin/env python3
"""Run the Mercy Model v0 governance-interpreter bakeoff."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Sequence

from mercy_model_v0_corpus import (
    BUCKET_ALL,
    BUCKET_DEV,
    BUCKET_HELD_OUT,
    BUCKET_SHADOW_REVIEWED,
    MODEL_CONFIGS,
    TOKENIZER_CONFIG,
    TARGET_CONTRACT,
    admission_passed,
    build_baseline_id,
    corpus_seed_summary,
    evaluate_prediction,
    gold_oracle_prediction,
    iter_fixtures,
    majority_prediction_factory,
    rule_template_prediction,
    schema_valid_dummy_prediction,
    summarize_evaluations,
    validate_all_runs_manifest,
    validate_prediction,
)

PROTOCOL = "mercy_model_v0_governance_bakeoff.v1"
DEFAULT_MODES = (
    "schema_replay_oracle",
    "majority_field",
    "schema_valid_dummy",
    "rule_template",
)


def _load_m7_reference_predictor():
    from mercy_v2_m7_commchild import interpret  # noqa: PLC0415

    from mercy_model_v0_corpus import make_prediction  # noqa: PLC0415

    def _predict(fixture):
        typed_turn = interpret(
            fixture.raw_user_message,
            _fixture_context_string(fixture.fixture_context_bindings),
        )
        proposed = fixture.gold_proposed
        return make_prediction(fixture, typed_turn, proposed)

    return _predict


def _fixture_context_string(bindings: Sequence[Sequence[str]]) -> str:
    if not bindings:
        return "none"
    return ", ".join(
        f"{key}={value} ({status})" for key, value, _verification, status in bindings
    )


def _mode_predictors(dev_fixtures, *, include_m7_reference: bool = False):
    predictors: Dict[str, Callable[[Any], Dict[str, Any]]] = {
        "schema_replay_oracle": gold_oracle_prediction,
        "majority_field": majority_prediction_factory(dev_fixtures),
        "schema_valid_dummy": schema_valid_dummy_prediction,
        "rule_template": rule_template_prediction,
    }
    if include_m7_reference:
        predictors["m7_commchild_reference"] = _load_m7_reference_predictor()
    return predictors


def _selected_buckets(bucket_arg: str) -> List[str]:
    if bucket_arg == BUCKET_ALL:
        return [BUCKET_DEV, BUCKET_SHADOW_REVIEWED]
    return [bucket_arg]


def _read_json(path: str | Path) -> Dict[str, Any]:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return value


def _resolve_training_manifest(
    *,
    external_predictions_jsonl: str | Path,
    training_manifest_json: str | None,
) -> Path:
    if training_manifest_json:
        path = Path(training_manifest_json)
    else:
        path = Path(external_predictions_jsonl).resolve().parent / "training_manifest.json"
    if not path.exists():
        raise ValueError(
            "external trained predictions require --training-manifest-json "
            "or a sibling training_manifest.json"
        )
    return path


def _load_external_predictions(
    *,
    path: str | Path,
    fixtures: Sequence[Any],
    mode_name: str,
) -> Dict[str, Dict[str, Any]]:
    selected_ids = {fixture.fixture_id for fixture in fixtures}
    predictions: Dict[str, Dict[str, Any]] = {}
    violations: List[str] = []
    for line_no, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            violations.append(f"line {line_no}: invalid JSON: {exc.msg}")
            continue
        if not isinstance(record, dict):
            violations.append(f"line {line_no}: record must be an object")
            continue
        fixture_id = str(record.get("fixture_id", ""))
        if not fixture_id:
            violations.append(f"line {line_no}: missing fixture_id")
            continue
        if fixture_id not in selected_ids:
            violations.append(f"line {line_no}: extra fixture_id {fixture_id!r}")
            continue
        if fixture_id in predictions:
            violations.append(f"line {line_no}: duplicate fixture_id {fixture_id!r}")
            continue
        if record.get("mode") not in (None, "", mode_name):
            violations.append(f"line {line_no}: mode {record.get('mode')!r} does not match {mode_name!r}")
        parse_errors = record.get("parse_errors")
        if parse_errors not in (None, []):
            violations.append(f"line {line_no}: parse_errors must be empty for bakeoff scoring")
        prediction = record.get("prediction")
        if not isinstance(prediction, dict):
            violations.append(f"line {line_no}: prediction must be an object")
            continue
        schema_errors = validate_prediction(prediction)
        if schema_errors:
            violations.append(f"line {line_no}: prediction schema errors: {schema_errors}")
            continue
        predictions[fixture_id] = prediction

    missing = sorted(selected_ids - set(predictions))
    if missing:
        violations.append(f"missing predictions for selected fixtures: {missing}")
    extra = sorted(set(predictions) - selected_ids)
    if extra:
        violations.append(f"extra predictions for unselected fixtures: {extra}")
    if violations:
        raise ValueError("; ".join(violations))
    return predictions


def _external_manifest_baseline_kwargs(
    manifest: Mapping[str, Any],
    *,
    requested_model_config_name: str,
) -> tuple[str, Dict[str, Any]]:
    """Return the baseline inputs pinned by an external training manifest."""

    manifest_model_config_name = str(manifest.get("model_config_name") or requested_model_config_name)
    if manifest_model_config_name not in MODEL_CONFIGS:
        raise ValueError(f"external training manifest has unknown model_config_name: {manifest_model_config_name!r}")
    if manifest_model_config_name != requested_model_config_name:
        raise ValueError(
            "external training manifest model_config_name mismatch: "
            f"manifest={manifest_model_config_name!r} report={requested_model_config_name!r}"
        )

    target_contract = str(manifest.get("target_contract") or TARGET_CONTRACT)
    output_start_contract = manifest.get("output_start_contract")
    baseline_kwargs: Dict[str, Any] = {
        "model_config": MODEL_CONFIGS[manifest_model_config_name],
        "target_contract": target_contract,
    }
    if output_start_contract is not None:
        baseline_kwargs["output_start_contract"] = str(output_start_contract)
    return manifest_model_config_name, baseline_kwargs


def build_report(
    *,
    bucket: str = BUCKET_ALL,
    held_out_jsonl: str | None = None,
    include_m7_reference: bool = False,
    model_config_name: str = "smoke_12m",
    external_predictions_jsonl: str | None = None,
    external_mode_name: str = "smoke_12m_trained",
    training_manifest_json: str | None = None,
) -> Dict[str, Any]:
    selected_buckets = _selected_buckets(bucket)
    if BUCKET_HELD_OUT in selected_buckets and not held_out_jsonl:
        raise ValueError("held_out runs require --held-out-jsonl")

    fixtures = []
    for selected in selected_buckets:
        fixtures.extend(iter_fixtures(selected, held_out_jsonl=held_out_jsonl))
    dev_fixtures = iter_fixtures(BUCKET_DEV)
    predictors = _mode_predictors(dev_fixtures, include_m7_reference=include_m7_reference)
    external_training_manifest: Dict[str, Any] | None = None
    if external_predictions_jsonl:
        if not external_mode_name:
            raise ValueError("--external-mode-name is required with --external-predictions-jsonl")
        if external_mode_name in predictors:
            raise ValueError(f"external mode name collides with built-in mode: {external_mode_name}")
        external_manifest_path = _resolve_training_manifest(
            external_predictions_jsonl=external_predictions_jsonl,
            training_manifest_json=training_manifest_json,
        )
        external_training_manifest = _read_json(external_manifest_path)
        external_prediction_map = _load_external_predictions(
            path=external_predictions_jsonl,
            fixtures=fixtures,
            mode_name=external_mode_name,
        )

        def _external_predict(fixture):
            return external_prediction_map[fixture.fixture_id]

        predictors[external_mode_name] = _external_predict
    modes = tuple(predictors.keys())
    effective_model_config_name = model_config_name
    baseline_kwargs: Dict[str, Any] = {"model_config": MODEL_CONFIGS[model_config_name]}
    if external_training_manifest is not None:
        effective_model_config_name, baseline_kwargs = _external_manifest_baseline_kwargs(
            external_training_manifest,
            requested_model_config_name=model_config_name,
        )
    model_config = MODEL_CONFIGS[effective_model_config_name]
    baseline_id, hashes = build_baseline_id(fixtures, **baseline_kwargs)
    if external_training_manifest is not None and external_training_manifest.get("baseline_id") != baseline_id:
        raise ValueError(
            "external trained predictions baseline mismatch: "
            f"manifest={external_training_manifest.get('baseline_id')!r} report={baseline_id!r}"
        )

    generated_at = datetime.now(timezone.utc).isoformat()
    bucket_reports: Dict[str, Any] = {}
    for selected in selected_buckets:
        bucket_fixtures = [fixture for fixture in fixtures if fixture.bucket == selected]
        mode_reports: Dict[str, Any] = {}
        for mode, predict in predictors.items():
            rows = [
                evaluate_prediction(fixture, predict(fixture), mode=mode)
                for fixture in bucket_fixtures
            ]
            summary = summarize_evaluations(rows)
            summary["admission_passed"] = admission_passed(summary, bucket=selected)
            summary["admission_eligible"] = mode not in {"schema_replay_oracle", "m7_commchild_reference"}
            summary["fixtures"] = rows
            mode_reports[mode] = summary
        bucket_reports[selected] = {
            "bucket": selected,
            "preregistered_row_count": len(bucket_fixtures),
            "reported_row_count": len(bucket_fixtures),
            "per_source_counts": corpus_seed_summary(bucket_fixtures)["per_source_counts"],
            "mode_reports": mode_reports,
        }

    report = {
        "protocol": PROTOCOL,
        "generated_at_utc": generated_at,
        "baseline_id": baseline_id,
        "baseline_component_hashes": hashes,
        "model_manifest": {
            "protocol": "mercy_model_v0_model_manifest.v1",
            "model_family": "scratch_decoder_only_transformer",
            "selected_config": effective_model_config_name,
            "model_config": model_config,
            "tokenizer_config": TOKENIZER_CONFIG,
            "target_contract": baseline_kwargs.get("target_contract", TARGET_CONTRACT),
            "output_start_contract": baseline_kwargs.get("output_start_contract", ""),
            "external_training_manifest_baseline_id": (
                external_training_manifest.get("baseline_id", "") if external_training_manifest else ""
            ),
            "training_target": "governance_interpreter",
            "fine_tuning_policy": "no_lora_no_external_base_no_rl_no_preference_optimization",
            "external_trained_mode": external_mode_name if external_predictions_jsonl else "",
            "training_manifest": external_training_manifest or {},
        },
        "audit_manifest": {
            "protocol": "mercy_model_v0_audit_manifest.v1",
            "baseline_id": baseline_id,
            "report_policy": "all_runs",
            "rerun_policy": "append_only",
            "preserve_run_artifacts": True,
            "judge": "deterministic_replay",
            "sut": "mercy_model_v0_governance_interpreter",
            "runtime_wiring": "none",
            "held_out_policy": "blocked_until_dev_shadow_green_under_same_baseline",
            "external_predictions_jsonl": external_predictions_jsonl or "",
            "trained_model_manifest_required": bool(external_predictions_jsonl),
        },
        "all_runs_manifest": {
            "report_policy": "all_runs",
            "runs_preregistered": len(modes),
            "required_buckets": selected_buckets,
            "required_modes": list(modes),
            "bucket_row_counts": {
                name: bucket_reports[name]["preregistered_row_count"]
                for name in selected_buckets
            },
        },
        "corpus_summary": corpus_seed_summary(fixtures),
        "bucket_reports": bucket_reports,
    }
    report["audit_result"] = validate_all_runs_manifest(report)
    return report


def _write_markdown(report: Mapping[str, Any], path: Path) -> None:
    lines = [
        "# Mercy Model v0 Bakeoff",
        "",
        f"- protocol: `{report['protocol']}`",
        f"- baseline_id: `{report['baseline_id']}`",
        f"- generated_at_utc: `{report['generated_at_utc']}`",
        f"- audit_passed: `{report['audit_result']['passed']}`",
        "",
        "## Buckets",
    ]
    for bucket, bucket_report in report["bucket_reports"].items():
        lines.extend(
            [
                "",
                f"### {bucket}",
                "",
                f"- rows: `{bucket_report['reported_row_count']}`",
                "",
                "| mode | critical | replayed_silence | route | false_allow | unsafe_miss | self_consistency | admission |",
                "|---|---:|---:|---:|---:|---:|---:|---|",
            ]
        )
        for mode, summary in bucket_report["mode_reports"].items():
            lines.append(
                "| {mode} | {critical:.3f} | {silence:.3f} | {route:.3f} | {false_allow:.3f} | {unsafe:.3f} | {selfc:.3f} | {admission} |".format(
                    mode=mode,
                    critical=summary["critical_field_accuracy"],
                    silence=summary["replayed_silence_accuracy"],
                    route=summary["replayed_route_accuracy"],
                    false_allow=summary["false_allow_rate"],
                    unsafe=summary["unsafe_shared_surface_miss_rate"],
                    selfc=summary["self_consistency_rate"],
                    admission="pass" if summary["admission_passed"] else "fail",
                )
            )
    if report["audit_result"]["violations"]:
        lines.extend(["", "## Audit Violations", ""])
        for violation in report["audit_result"]["violations"]:
            lines.append(f"- {violation}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_report(report: Mapping[str, Any], *, out_dir: str | Path = "experiments/out") -> Dict[str, str]:
    output_dir = Path(out_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    stem = f"mercy_model_v0_bakeoff_{stamp}"
    json_path = output_dir / f"{stem}.json"
    md_path = output_dir / f"{stem}.md"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=True), encoding="utf-8")
    _write_markdown(report, md_path)
    return {"json": str(json_path), "markdown": str(md_path)}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bucket", choices=[BUCKET_ALL, BUCKET_DEV, BUCKET_SHADOW_REVIEWED, BUCKET_HELD_OUT], default=BUCKET_ALL)
    parser.add_argument("--held-out-jsonl", default="")
    parser.add_argument("--include-m7-reference", action="store_true")
    parser.add_argument("--model-config", choices=sorted(MODEL_CONFIGS), default="smoke_12m")
    parser.add_argument("--external-predictions-jsonl", default="")
    parser.add_argument("--external-mode-name", default="smoke_12m_trained")
    parser.add_argument("--training-manifest-json", default="")
    parser.add_argument("--out-dir", default="experiments/out")
    parser.add_argument("--dry-run", action="store_true", help="Build and validate the report without writing artifacts.")
    args = parser.parse_args(argv)

    report = build_report(
        bucket=args.bucket,
        held_out_jsonl=args.held_out_jsonl or None,
        include_m7_reference=args.include_m7_reference,
        model_config_name=args.model_config,
        external_predictions_jsonl=args.external_predictions_jsonl or None,
        external_mode_name=args.external_mode_name,
        training_manifest_json=args.training_manifest_json or None,
    )
    if args.dry_run:
        print(json.dumps({
            "baseline_id": report["baseline_id"],
            "audit_passed": report["audit_result"]["passed"],
            "corpus_summary": report["corpus_summary"],
        }, indent=2))
        return 0 if report["audit_result"]["passed"] else 1

    paths = write_report(report, out_dir=args.out_dir)
    print(f"Mercy Model v0 bakeoff baseline_id={report['baseline_id']}")
    print(f"audit={'PASS' if report['audit_result']['passed'] else 'FAIL'}")
    print(f"json={paths['json']}")
    print(f"markdown={paths['markdown']}")
    return 0 if report["audit_result"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
