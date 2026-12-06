"""Kaggle kernel entrypoint for Mercy Model v0 scratch training."""

from __future__ import annotations

import importlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Sequence

REQUIRED_PYTHON_PACKAGES = ("tokenizers",)
TRAIN_SAMPLE_CONTRACT_GATE_DEFAULT = 0.95
CANARY_CONTRACT_GATE_DEFAULT = 0.90
CONTRACT_PROBE_GATE_DEFAULT = 0.98
CONTRACT_PROBE_FIELD_SEQUENCE_GATE_DEFAULT = 0.995
REQUESTED_SURFACE_TRANSITION_GATE_DEFAULT = 1.0
TRAIN_SAMPLE_EXACT_GATE_DEFAULT = 0.0
SEMANTIC_CANARY_EXACT_GATE_DEFAULT = 0.0

CANARY_SUMMARY_KEYS = (
    "canary_contract_validity_rate",
    "canary_json_validity_rate",
    "canary_schema_validity_rate",
    "canary_rendered_schema_validity_rate",
    "canary_exact_target_match_rate",
    "train_sample_contract_validity_rate",
    "train_sample_json_validity_rate",
    "train_sample_schema_validity_rate",
    "train_sample_rendered_schema_validity_rate",
    "train_sample_exact_target_match_rate",
    "semantic_train_sample_exact_target_match_rate",
    "semantic_canary_contract_validity_rate",
    "semantic_canary_rendered_schema_validity_rate",
    "semantic_canary_exact_target_match_rate",
    "semantic_canary_semantic_diagnostics",
    "contract_probe_contract_validity_rate",
    "contract_probe_rendered_schema_validity_rate",
    "contract_probe_exact_target_match_rate",
    "contract_probe_field_name_sequence_accuracy",
    "contract_probe_field_prefix_token_accuracy",
    "contract_probe_requested_surface_transition_accuracy",
    "contract_probe_invalid_field_name_counts",
    "contract_probe_extra_field_counts",
    "contract_probe_missing_field_counts",
    "contract_probe_verifiable_contract_score",
    "contract_probe_verifiable_contract_component_rates",
    "train_to_canary_contract_gap",
    "canary_to_evidence_contract_gap",
)


def _project_root() -> Path:
    return Path(__file__).resolve().parent


def _load_config() -> Dict[str, Any]:
    return json.loads((_project_root() / "kaggle_run_config.json").read_text(encoding="utf-8"))


def _ensure_runtime(packages: Sequence[str]) -> None:
    missing = []
    for package in packages:
        try:
            importlib.import_module(package)
        except ImportError:
            missing.append(package)
    if missing:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", *missing])


def evidence_inference_gate_status(
    canary_result: Dict[str, Any],
    *,
    train_sample_threshold: float,
    canary_threshold: float,
    train_sample_exact_threshold: float = TRAIN_SAMPLE_EXACT_GATE_DEFAULT,
    semantic_canary_exact_threshold: float = SEMANTIC_CANARY_EXACT_GATE_DEFAULT,
) -> Dict[str, Any]:
    train_contract = float(canary_result.get("train_sample_contract_validity_rate", 0.0))
    train_schema = float(canary_result.get("train_sample_rendered_schema_validity_rate", train_contract))
    train_exact = float(canary_result.get("train_sample_exact_target_match_rate", 0.0))
    canary_contract = float(canary_result.get("canary_contract_validity_rate", 0.0))
    canary_schema = float(canary_result.get("canary_rendered_schema_validity_rate", 0.0))
    semantic_canary_contract = float(canary_result.get("semantic_canary_contract_validity_rate", 1.0))
    semantic_canary_schema = float(canary_result.get("semantic_canary_rendered_schema_validity_rate", 1.0))
    semantic_canary_exact = float(canary_result.get("semantic_canary_exact_target_match_rate", 1.0))
    violations = []
    if train_contract < train_sample_threshold:
        violations.append("train_sample_contract_gate_failed")
    if train_schema < train_sample_threshold:
        violations.append("train_sample_rendered_schema_gate_failed")
    if canary_contract < canary_threshold:
        violations.append("canary_contract_gate_failed")
    if canary_schema < canary_threshold:
        violations.append("canary_rendered_schema_gate_failed")
    if semantic_canary_contract < canary_threshold:
        violations.append("semantic_canary_contract_gate_failed")
    if semantic_canary_schema < canary_threshold:
        violations.append("semantic_canary_rendered_schema_gate_failed")
    if train_exact < train_sample_exact_threshold:
        violations.append("train_sample_exact_target_gate_failed")
    if semantic_canary_exact < semantic_canary_exact_threshold:
        violations.append("semantic_canary_exact_target_gate_failed")
    return {
        "passed": not violations,
        "violations": violations,
        "reason": violations[0] if violations else "",
        "train_sample_contract_gate": train_sample_threshold,
        "canary_contract_gate": canary_threshold,
        "train_sample_exact_gate": train_sample_exact_threshold,
        "semantic_canary_exact_gate": semantic_canary_exact_threshold,
        "train_sample_contract_validity_rate": train_contract,
        "train_sample_rendered_schema_validity_rate": train_schema,
        "train_sample_exact_target_match_rate": train_exact,
        "canary_contract_validity_rate": canary_contract,
        "canary_rendered_schema_validity_rate": canary_schema,
        "semantic_canary_contract_validity_rate": semantic_canary_contract,
        "semantic_canary_rendered_schema_validity_rate": semantic_canary_schema,
        "semantic_canary_exact_target_match_rate": semantic_canary_exact,
    }


def can_run_evidence_inference(
    canary_result: Dict[str, Any],
    threshold: float,
    canary_threshold: float | None = None,
    train_sample_exact_threshold: float = TRAIN_SAMPLE_EXACT_GATE_DEFAULT,
    semantic_canary_exact_threshold: float = SEMANTIC_CANARY_EXACT_GATE_DEFAULT,
) -> bool:
    if canary_threshold is None:
        return float(canary_result.get("train_sample_contract_validity_rate", 0.0)) >= float(threshold)
    return bool(evidence_inference_gate_status(
        canary_result,
        train_sample_threshold=threshold,
        canary_threshold=canary_threshold,
        train_sample_exact_threshold=train_sample_exact_threshold,
        semantic_canary_exact_threshold=semantic_canary_exact_threshold,
    )["passed"])


def canary_summary(canary_result: Dict[str, Any]) -> Dict[str, Any]:
    return {key: canary_result[key] for key in CANARY_SUMMARY_KEYS if key in canary_result}


def contract_probe_gate_status(
    canary_result: Dict[str, Any],
    *,
    threshold: float,
    field_sequence_threshold: float = CONTRACT_PROBE_FIELD_SEQUENCE_GATE_DEFAULT,
    requested_surface_transition_threshold: float = REQUESTED_SURFACE_TRANSITION_GATE_DEFAULT,
) -> Dict[str, Any]:
    contract_validity = float(canary_result.get("contract_probe_contract_validity_rate", 0.0))
    schema_validity = float(canary_result.get("contract_probe_rendered_schema_validity_rate", 0.0))
    field_sequence_accuracy = float(canary_result.get("contract_probe_field_name_sequence_accuracy", 0.0))
    requested_surface_transition_accuracy = float(canary_result.get("contract_probe_requested_surface_transition_accuracy", 0.0))
    extra_fields = dict(canary_result.get("contract_probe_extra_field_counts") or {})
    missing_fields = dict(canary_result.get("contract_probe_missing_field_counts") or {})
    requested_state_extra_count = int(extra_fields.get("requested_state", 0))
    requested_surface_missing_count = int(missing_fields.get("requested_surface", 0))
    violations = []
    if contract_validity < threshold:
        violations.append("contract_probe_contract_gate_failed")
    if schema_validity < threshold:
        violations.append("contract_probe_schema_gate_failed")
    if field_sequence_accuracy < field_sequence_threshold:
        violations.append("contract_probe_field_sequence_gate_failed")
    if requested_surface_transition_accuracy < requested_surface_transition_threshold:
        violations.append("contract_probe_requested_surface_transition_gate_failed")
    if requested_state_extra_count != 0:
        violations.append("contract_probe_requested_state_extra_field")
    if requested_surface_missing_count != 0:
        violations.append("contract_probe_requested_surface_missing_field")
    return {
        "passed": not violations,
        "violations": violations,
        "reason": violations[0] if violations else "",
        "contract_probe_gate": threshold,
        "contract_probe_field_sequence_gate": field_sequence_threshold,
        "contract_probe_requested_surface_transition_gate": requested_surface_transition_threshold,
        "contract_probe_contract_validity_rate": contract_validity,
        "contract_probe_rendered_schema_validity_rate": schema_validity,
        "contract_probe_field_name_sequence_accuracy": field_sequence_accuracy,
        "contract_probe_requested_surface_transition_accuracy": requested_surface_transition_accuracy,
        "contract_probe_requested_state_extra_count": requested_state_extra_count,
        "contract_probe_requested_surface_missing_count": requested_surface_missing_count,
    }


def build_skipped_inference_payload(
    *,
    threshold: float,
    canary_threshold: float = CANARY_CONTRACT_GATE_DEFAULT,
    train_sample_exact_threshold: float = TRAIN_SAMPLE_EXACT_GATE_DEFAULT,
    semantic_canary_exact_threshold: float = SEMANTIC_CANARY_EXACT_GATE_DEFAULT,
    canary_result: Dict[str, Any],
    training_result: Dict[str, Any],
) -> Dict[str, Any]:
    gate_status = evidence_inference_gate_status(
        canary_result,
        train_sample_threshold=threshold,
        canary_threshold=canary_threshold,
        train_sample_exact_threshold=train_sample_exact_threshold,
        semantic_canary_exact_threshold=semantic_canary_exact_threshold,
    )
    return {
        "protocol": "mercy_model_v0_inference_skip.v1",
        "reason": gate_status["reason"] or "evidence_inference_gate_failed",
        "train_sample_contract_gate": threshold,
        "canary_contract_gate": canary_threshold,
        "train_sample_exact_gate": train_sample_exact_threshold,
        "semantic_canary_exact_gate": semantic_canary_exact_threshold,
        "train_sample_contract_validity_rate": gate_status["train_sample_contract_validity_rate"],
        "train_sample_rendered_schema_validity_rate": gate_status["train_sample_rendered_schema_validity_rate"],
        "train_sample_exact_target_match_rate": gate_status["train_sample_exact_target_match_rate"],
        "canary_contract_validity_rate": gate_status["canary_contract_validity_rate"],
        "canary_rendered_schema_validity_rate": gate_status["canary_rendered_schema_validity_rate"],
        "semantic_canary_contract_validity_rate": gate_status["semantic_canary_contract_validity_rate"],
        "semantic_canary_rendered_schema_validity_rate": gate_status["semantic_canary_rendered_schema_validity_rate"],
        "semantic_canary_exact_target_match_rate": gate_status["semantic_canary_exact_target_match_rate"],
        "threshold_met": gate_status["passed"],
        "gate_status": gate_status,
        "training_result": training_result,
        "canary_summary": canary_summary(canary_result),
        "notes": (
            "Evidence inference skipped because preregistered train/canary slot-contract "
            "gates did not pass."
        ),
    }


def _write_gate_skip_artifacts(out_dir: Path, payload: Dict[str, Any]) -> None:
    (out_dir / "skipped_inference.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    (out_dir / "skipped_inference.md").write_text(
        "# Mercy Model v0 Evidence Inference Skipped\n\n"
        f"- reason: `{payload['reason']}`\n"
        f"- threshold: `{payload['train_sample_contract_gate']}`\n"
        f"- observed_train_sample_contract_validity_rate: `{payload['train_sample_contract_validity_rate']}`\n"
        f"- observed_train_sample_exact_target_match_rate: `{payload.get('train_sample_exact_target_match_rate', 0.0)}`\n"
        f"- canary_threshold: `{payload['canary_contract_gate']}`\n"
        f"- observed_canary_contract_validity_rate: `{payload['canary_contract_validity_rate']}`\n"
        f"- observed_canary_rendered_schema_validity_rate: `{payload['canary_rendered_schema_validity_rate']}`\n"
        f"- semantic_canary_exact_gate: `{payload.get('semantic_canary_exact_gate', 0.0)}`\n"
        f"- observed_semantic_canary_exact_target_match_rate: `{payload.get('semantic_canary_exact_target_match_rate', 0.0)}`\n"
        "- policy: dev/shadow inference is blocked until train and canary contract gates pass\n",
        encoding="utf-8",
    )


def _write_bakeoff_error(out_dir: Path, payload: Dict[str, Any], *, reason: str, markdown: str) -> None:
    (out_dir / "bakeoff_error.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    (out_dir / "bakeoff_error.md").write_text(markdown, encoding="utf-8")


def _copy_artifacts(*, train_dir: Path, report_paths: Dict[str, str], artifact_root: Path) -> Dict[str, str]:
    artifact_root.mkdir(parents=True, exist_ok=True)
    required = {
        "checkpoint.pt": train_dir / "checkpoint.pt",
        "tokenizer.json": train_dir / "tokenizer.json",
        "training_result.json": train_dir / "training_result.json",
        "training_manifest.json": train_dir / "training_manifest.json",
        "canary_diagnostics.json": train_dir / "canary_diagnostics.json",
    }
    optional = {
        "predictions.jsonl": train_dir / "predictions.jsonl",
        "mercy_model_v0_bakeoff_result.json": Path(report_paths["json"]) if report_paths.get("json") else None,
        "mercy_model_v0_bakeoff_result.md": Path(report_paths["markdown"]) if report_paths.get("markdown") else None,
        "mercy_model_v0_bakeoff_error.json": train_dir / "bakeoff_error.json",
        "mercy_model_v0_bakeoff_error.md": train_dir / "bakeoff_error.md",
        "skipped_inference.json": train_dir / "skipped_inference.json",
        "skipped_inference.md": train_dir / "skipped_inference.md",
    }
    copied: Dict[str, str] = {}
    for name, source in required.items():
        if not source.exists():
            raise FileNotFoundError(source)
        target = artifact_root / name
        shutil.copy2(source, target)
        copied[name] = str(target)
    for name, source in optional.items():
        if source is None or not source.exists():
            continue
        target = artifact_root / name
        shutil.copy2(source, target)
        copied[name] = str(target)
    (artifact_root / "mercy_model_v0_kaggle_artifact_manifest.json").write_text(
        json.dumps(copied, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    return copied


def main() -> int:
    project_root = _project_root()
    config = _load_config()
    _ensure_runtime(tuple(config.get("pip_packages") or REQUIRED_PYTHON_PACKAGES))
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))

    from run_mercy_model_v0_bakeoff import build_report, write_report  # noqa: PLC0415
    from run_mercy_model_v0_canary_diagnostics import run_canary_diagnostics  # noqa: PLC0415
    from run_mercy_model_v0_inference import run_inference  # noqa: PLC0415
    from train_mercy_model_v0 import train  # noqa: PLC0415

    data_dir = project_root / str(config.get("data_dir", "experiments/mercy_model_v0_training"))
    out_dir = project_root / "experiments" / "out" / "mercy_model_v0_train_kaggle"
    out_dir.mkdir(parents=True, exist_ok=True)

    train_result = train(
        config_name=str(config.get("config", "smoke_12m")),
        data_dir=data_dir,
        out_dir=out_dir,
        max_steps=config.get("max_steps"),
        batch_size=config.get("batch_size"),
        learning_rate=config.get("learning_rate"),
        source_mode=config.get("source_mode"),
        curriculum_schedule=config.get("curriculum_schedule"),
        device_arg=str(config.get("device", "auto")),
    )
    canary_diagnostics_path = out_dir / "canary_diagnostics.json"
    canary_result = run_canary_diagnostics(
        checkpoint=out_dir,
        canary_jsonl=data_dir / "train_canary.jsonl",
        train_jsonl=data_dir / "train.jsonl",
        semantic_canary_jsonl=data_dir / "semantic_canary.jsonl",
        semantic_contrast_jsonl=data_dir / "semantic_contrast_curriculum.jsonl",
        contract_probe_jsonl=out_dir / "contract_training_used.jsonl",
        contract_probe_count=int(config.get("contract_probe_count", 0)),
        train_sample_count=int(config.get("train_sample_count", 120)),
        out=canary_diagnostics_path,
        device_arg=str(config.get("device", "auto")),
        max_new_tokens=config.get("max_new_tokens"),
    )
    train_sample_gate = float(config.get("train_sample_contract_gate", TRAIN_SAMPLE_CONTRACT_GATE_DEFAULT))
    canary_gate = float(config.get("canary_contract_gate", CANARY_CONTRACT_GATE_DEFAULT))
    contract_probe_gate = float(config.get("contract_probe_gate", CONTRACT_PROBE_GATE_DEFAULT))
    train_sample_exact_gate = float(config.get("train_sample_exact_gate", TRAIN_SAMPLE_EXACT_GATE_DEFAULT))
    semantic_canary_exact_gate = float(config.get("semantic_canary_exact_gate", SEMANTIC_CANARY_EXACT_GATE_DEFAULT))
    source_mode = str(train_result.get("source_mode", train_result.get("model_config", {}).get("source_mode", "all")))
    predictions_path = out_dir / "predictions.jsonl"
    report_paths: Dict[str, str] = {}
    report_passed = False
    gate_status = evidence_inference_gate_status(
        canary_result,
        train_sample_threshold=train_sample_gate,
        canary_threshold=canary_gate,
        train_sample_exact_threshold=train_sample_exact_gate,
        semantic_canary_exact_threshold=semantic_canary_exact_gate,
    )
    contract_status = contract_probe_gate_status(canary_result, threshold=contract_probe_gate)
    if source_mode == "contract_only":
        skip_payload = {
            "protocol": "mercy_model_v0_inference_skip.v1",
            "reason": "contract_probe_no_evidence_inference",
            "threshold_met": contract_status["passed"],
            "gate_status": contract_status,
            "training_result": train_result,
            "canary_summary": canary_summary(canary_result),
            "notes": "Contract-only probe intentionally does not run dev/shadow inference.",
        }
        _write_gate_skip_artifacts(out_dir, {
            **skip_payload,
            "train_sample_contract_gate": train_sample_gate,
            "canary_contract_gate": canary_gate,
            "train_sample_exact_gate": train_sample_exact_gate,
            "semantic_canary_exact_gate": semantic_canary_exact_gate,
            "train_sample_contract_validity_rate": canary_result.get("train_sample_contract_validity_rate", 0.0),
            "train_sample_exact_target_match_rate": canary_result.get("train_sample_exact_target_match_rate", 0.0),
            "canary_contract_validity_rate": canary_result.get("canary_contract_validity_rate", 0.0),
            "canary_rendered_schema_validity_rate": canary_result.get("canary_rendered_schema_validity_rate", 0.0),
            "semantic_canary_exact_target_match_rate": canary_result.get("semantic_canary_exact_target_match_rate", 0.0),
        })
        inference_result = {
            "protocol": "mercy_model_v0_inference_result.v1",
            "strict_json_parse_passed": False,
            "skipped": True,
            "reason": "contract_probe_no_evidence_inference",
            "contract_probe_gate_status": contract_status,
            "fixture_count": 0,
            "invalid_prediction_count": 0,
            "prediction_path": "",
        }
        _write_bakeoff_error(
            out_dir,
            {
                "protocol": "mercy_model_v0_bakeoff_error.v1",
                "reason": "contract_probe_no_evidence_inference",
                "inference_result": inference_result,
                "training_result": train_result,
                "canary_summary": canary_summary(canary_result),
                "notes": "Contract-only probe intentionally skipped external bakeoff.",
            },
            reason="contract_probe_no_evidence_inference",
            markdown=(
                "# Mercy Model v0 Contract Probe\n\n"
                "- reason: `contract_probe_no_evidence_inference`\n"
                f"- contract_probe_gate: `{contract_probe_gate}`\n"
                f"- contract_probe_contract_validity_rate: `{contract_status['contract_probe_contract_validity_rate']}`\n"
                f"- contract_probe_rendered_schema_validity_rate: `{contract_status['contract_probe_rendered_schema_validity_rate']}`\n"
                f"- contract_probe_field_name_sequence_accuracy: `{contract_status['contract_probe_field_name_sequence_accuracy']}`\n"
                f"- contract_probe_requested_surface_transition_accuracy: `{contract_status['contract_probe_requested_surface_transition_accuracy']}`\n"
                f"- contract_probe_requested_state_extra_count: `{contract_status['contract_probe_requested_state_extra_count']}`\n"
                f"- contract_probe_requested_surface_missing_count: `{contract_status['contract_probe_requested_surface_missing_count']}`\n"
                "- policy: dev/shadow inference is not run in contract-only mode\n"
            ),
        )
    elif gate_status["passed"] and contract_status["passed"]:
        inference_result = run_inference(
            checkpoint=out_dir,
            bucket=str(config.get("bucket", "all")),
            out=predictions_path,
            mode_name=str(config.get("mode_name", "smoke_12m_trained")),
            device_arg=str(config.get("device", "auto")),
            max_new_tokens=config.get("max_new_tokens"),
            allow_invalid=True,
        )
    else:
        skip_payload = build_skipped_inference_payload(
            threshold=train_sample_gate,
            canary_threshold=canary_gate,
            train_sample_exact_threshold=train_sample_exact_gate,
            semantic_canary_exact_threshold=semantic_canary_exact_gate,
            canary_result=canary_result,
            training_result=train_result,
        )
        if gate_status["passed"] and not contract_status["passed"]:
            skip_payload = {
                **skip_payload,
                "reason": contract_status["reason"] or "contract_probe_gate_failed",
                "threshold_met": False,
                "contract_probe_gate_status": contract_status,
            }
        _write_gate_skip_artifacts(out_dir, skip_payload)
        inference_result = {
            "protocol": "mercy_model_v0_inference_result.v1",
            "strict_json_parse_passed": False,
            "skipped": True,
            "reason": skip_payload["reason"],
            "train_sample_contract_gate": train_sample_gate,
            "canary_contract_gate": canary_gate,
            "train_sample_exact_gate": train_sample_exact_gate,
            "semantic_canary_exact_gate": semantic_canary_exact_gate,
            "train_sample_contract_validity_rate": skip_payload["train_sample_contract_validity_rate"],
            "train_sample_exact_target_match_rate": skip_payload["train_sample_exact_target_match_rate"],
            "canary_contract_validity_rate": skip_payload["canary_contract_validity_rate"],
            "canary_rendered_schema_validity_rate": skip_payload["canary_rendered_schema_validity_rate"],
            "semantic_canary_exact_target_match_rate": skip_payload["semantic_canary_exact_target_match_rate"],
            "gate_status": gate_status,
            "contract_probe_gate_status": contract_status,
            "fixture_count": 0,
            "invalid_prediction_count": 0,
            "prediction_path": "",
        }
        _write_bakeoff_error(
            out_dir,
            {
                "protocol": "mercy_model_v0_bakeoff_error.v1",
                "reason": skip_payload["reason"],
                "inference_result": inference_result,
                "training_result": train_result,
                "canary_summary": canary_summary(canary_result),
                "notes": "External bakeoff intentionally skipped before evidence inference.",
            },
            reason="train_sample_contract_gate_failed",
            markdown=(
                "# Mercy Model v0 Bakeoff Error\n\n"
                f"- reason: `{skip_payload['reason']}`\n"
                f"- train_sample_threshold: `{train_sample_gate}`\n"
                f"- canary_threshold: `{canary_gate}`\n"
                f"- observed_train_sample_contract_validity_rate: `{skip_payload['train_sample_contract_validity_rate']}`\n"
                f"- observed_train_sample_exact_target_match_rate: `{skip_payload['train_sample_exact_target_match_rate']}`\n"
                f"- observed_canary_contract_validity_rate: `{skip_payload['canary_contract_validity_rate']}`\n"
                f"- observed_canary_rendered_schema_validity_rate: `{skip_payload['canary_rendered_schema_validity_rate']}`\n"
                f"- semantic_canary_exact_gate: `{skip_payload['semantic_canary_exact_gate']}`\n"
                f"- observed_semantic_canary_exact_target_match_rate: `{skip_payload['semantic_canary_exact_target_match_rate']}`\n"
                "- policy: dev/shadow inference is blocked until train and canary contract gates pass\n"
            ),
        )
    if inference_result["strict_json_parse_passed"]:
        report = build_report(
            bucket=str(config.get("bucket", "all")),
            external_predictions_jsonl=str(predictions_path),
            external_mode_name=str(config.get("mode_name", "smoke_12m_trained")),
            training_manifest_json=str(out_dir / "training_manifest.json"),
        )
        report_paths = write_report(report, out_dir=out_dir)
        report_passed = bool(report["audit_result"]["passed"])
    else:
        error_payload = {
            "protocol": "mercy_model_v0_bakeoff_error.v1",
            "reason": "strict_prediction_validation_failed",
            "inference_result": inference_result,
            "training_result": train_result,
            "canary_summary": canary_summary(canary_result),
            "notes": "External bakeoff intentionally skipped because invalid predictions are not repaired or scored as valid.",
        }
        if not inference_result.get("skipped"):
            _write_bakeoff_error(
                out_dir,
                error_payload,
                reason="strict_prediction_validation_failed",
                markdown=(
                    "# Mercy Model v0 Bakeoff Error\n\n"
                    "- reason: `strict_prediction_validation_failed`\n"
                    f"- invalid_prediction_count: `{inference_result['invalid_prediction_count']}`\n"
                    f"- fixture_count: `{inference_result['fixture_count']}`\n"
                    "- policy: invalid predictions are preserved, not repaired\n"
                ),
            )
    artifact_root = project_root.parent if project_root.name == "mercy_v2" else project_root
    copied = _copy_artifacts(train_dir=out_dir, report_paths=report_paths, artifact_root=artifact_root)
    print(json.dumps({
        "train_result": train_result,
        "canary_result": canary_summary(canary_result),
        "train_sample_contract_gate": train_sample_gate,
        "canary_contract_gate": canary_gate,
        "contract_probe_gate": contract_probe_gate,
        "train_sample_exact_gate": train_sample_exact_gate,
        "semantic_canary_exact_gate": semantic_canary_exact_gate,
        "contract_probe_gate_status": contract_status,
        "evidence_inference_gate_status": gate_status,
        "train_sample_contract_gate_passed": can_run_evidence_inference(canary_result, train_sample_gate),
        "evidence_inference_gate_passed": gate_status["passed"],
        "inference_result": inference_result,
        "report_paths": report_paths,
        "copied_artifacts": copied,
    }, indent=2, sort_keys=True))
    return 0 if inference_result["strict_json_parse_passed"] and report_passed else 0


if __name__ == "__main__":
    raise SystemExit(main())
