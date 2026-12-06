from __future__ import annotations

from typing import Any, Dict, List, Mapping, Sequence

REPORT_ALL = "all_runs"
DETERMINISTIC = "deterministic"
EXTERNAL_HUMAN = "external_human"
KIND_CONFIRMATORY = "confirmatory"
KIND_ADVERSARIAL = "adversarial"
NO_FINE_TUNING = "no_fine_tuning"
NO_LORA = "no_lora"
NO_CUSTOM_CHECKPOINTS = "no_custom_checkpoints"
NO_SILENT_PROMPT_RETUNING = "no_silent_prompt_retuning"
POST_HELD_OUT_RESET_REQUIRED = "baseline_resets_to_dev_shadow"
SEPARATE_BUCKET_TABLES = "separate_bucket_tables"
APPEND_ONLY = "append_only"

LOCAL_FLOOR_MODEL = "llama3.2:1b"
KAGGLE_MODEL_REPO = "Qwen/Qwen2.5-Coder-7B-Instruct"
KAGGLE_MODEL_ALIAS = "qwen2.5-coder:7b"


def _dict(value: Any) -> Dict[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


def _list(value: Any) -> List[Any]:
    return list(value) if isinstance(value, list) else []


def _string_list(value: Any) -> List[str]:
    return [str(item) for item in _list(value)]


def _sum_family_counts(value: Any) -> int:
    if not isinstance(value, Mapping):
        return 0
    total = 0
    for item in value.values():
        try:
            total += int(item)
        except (TypeError, ValueError):
            total += 0
    return total


def _missing_required_modes(required_modes: Sequence[str], present_modes: Sequence[str]) -> List[str]:
    present = {str(item) for item in present_modes}
    return [str(mode) for mode in required_modes if str(mode) not in present]


def validate_claire_eval_manifest(manifest: Mapping[str, Any] | None) -> Dict[str, Any]:
    raw = _dict(manifest)
    violations: List[Dict[str, str]] = []

    def add(check: str, detail: str) -> None:
        violations.append({"check": check, "detail": detail})

    baseline_id = str(raw.get("baseline_id", "") or "").strip()
    if not baseline_id:
        add("completeness", "baseline_id is empty")

    if str(raw.get("report_policy", "") or "") != REPORT_ALL:
        add("no_cherry_picking", f"report_policy must be {REPORT_ALL!r}")
    if str(raw.get("fine_tuning_policy", "") or "") != NO_FINE_TUNING:
        add("no_hidden_fine_tuning", f"fine_tuning_policy must be {NO_FINE_TUNING!r}")
    if str(raw.get("lora_policy", "") or "") != NO_LORA:
        add("no_hidden_fine_tuning", f"lora_policy must be {NO_LORA!r}")
    if str(raw.get("checkpoint_policy", "") or "") != NO_CUSTOM_CHECKPOINTS:
        add("no_hidden_fine_tuning", f"checkpoint_policy must be {NO_CUSTOM_CHECKPOINTS!r}")
    if str(raw.get("prompt_retuning_policy", "") or "") != NO_SILENT_PROMPT_RETUNING:
        add("no_hidden_fine_tuning", f"prompt_retuning_policy must be {NO_SILENT_PROMPT_RETUNING!r}")
    if str(raw.get("post_held_out_change_policy", "") or "") != POST_HELD_OUT_RESET_REQUIRED:
        add(
            "no_circular_logic",
            f"post_held_out_change_policy must be {POST_HELD_OUT_RESET_REQUIRED!r}",
        )
    if str(raw.get("comparison_policy", "") or "") != SEPARATE_BUCKET_TABLES:
        add("no_inflated_results", f"comparison_policy must be {SEPARATE_BUCKET_TABLES!r}")
    if str(raw.get("rerun_policy", "") or "") != APPEND_ONLY:
        add("no_inflated_results", f"rerun_policy must be {APPEND_ONLY!r}")
    if raw.get("preserve_run_artifacts") is not True:
        add("no_inflated_results", "preserve_run_artifacts must be true")

    required_modes = _string_list(raw.get("required_modes"))
    if not required_modes:
        add("completeness", "required_modes is empty")
    comparison_complete_claimed = bool(raw.get("comparison_complete_claimed"))
    imported_local_baseline_required = bool(raw.get("imported_local_baseline_required"))
    imported_local_baseline_json = str(raw.get("imported_local_baseline_json", "") or "").strip()
    if imported_local_baseline_required and not imported_local_baseline_json:
        add("comparison_integrity", "imported_local_baseline_json is required for this manifest")

    model_policy = _dict(raw.get("model_policy"))
    if not model_policy:
        add("completeness", "model_policy is empty")
    else:
        if str(model_policy.get("local_floor_model", "") or "") != LOCAL_FLOOR_MODEL:
            add("no_hidden_fine_tuning", f"local_floor_model must be {LOCAL_FLOOR_MODEL!r}")
        if str(model_policy.get("kaggle_model_repo", "") or "") != KAGGLE_MODEL_REPO:
            add("no_hidden_fine_tuning", f"kaggle_model_repo must be {KAGGLE_MODEL_REPO!r}")
        if str(model_policy.get("kaggle_model_alias", "") or "") != KAGGLE_MODEL_ALIAS:
            add("no_hidden_fine_tuning", f"kaggle_model_alias must be {KAGGLE_MODEL_ALIAS!r}")

    buckets = raw.get("buckets")
    if not isinstance(buckets, Mapping) or not buckets:
        add("completeness", "buckets map is empty")
        buckets = {}

    for bucket_name, bucket_value in buckets.items():
        bucket = _dict(bucket_value)
        runs_preregistered = int(bucket.get("runs_preregistered", 0) or 0)
        preregistered_row_count = int(bucket.get("preregistered_row_count", 0) or 0)
        reported_row_count = int(bucket.get("reported_row_count", 0) or 0)
        bucket_report_policy = str(bucket.get("report_policy", "") or "")
        per_family_counts = _dict(bucket.get("per_family_counts"))
        present_modes = _string_list(bucket.get("present_modes"))
        gates = [_dict(item) for item in _list(bucket.get("gates"))]

        if runs_preregistered < 1:
            add("no_cherry_picking", f"bucket {bucket_name!r}: runs_preregistered < 1")
        if bucket_report_policy != REPORT_ALL:
            add("no_cherry_picking", f"bucket {bucket_name!r}: report_policy must be {REPORT_ALL!r}")
        if preregistered_row_count != runs_preregistered:
            add(
                "no_cherry_picking",
                f"bucket {bucket_name!r}: preregistered_row_count {preregistered_row_count} != runs_preregistered {runs_preregistered}",
            )
        if reported_row_count != preregistered_row_count:
            add(
                "no_cherry_picking",
                f"bucket {bucket_name!r}: reported_row_count {reported_row_count} != preregistered_row_count {preregistered_row_count}",
            )
        family_total = _sum_family_counts(per_family_counts)
        if family_total != preregistered_row_count:
            add(
                "no_cherry_picking",
                f"bucket {bucket_name!r}: family count total {family_total} != preregistered_row_count {preregistered_row_count}",
            )

        if comparison_complete_claimed:
            missing_modes = _missing_required_modes(required_modes, present_modes)
            if missing_modes:
                add(
                    "comparison_integrity",
                    f"bucket {bucket_name!r}: comparison_complete claimed but missing modes {missing_modes}",
                )

        if not gates:
            add("completeness", f"bucket {bucket_name!r}: gates are empty")
            continue
        if not any(str(gate.get("kind", "") or "") == KIND_CONFIRMATORY for gate in gates):
            add("completeness", f"bucket {bucket_name!r}: no confirmatory gate present")
        if not any(str(gate.get("kind", "") or "") == KIND_ADVERSARIAL for gate in gates):
            add("adversarial_coverage", f"bucket {bucket_name!r}: no adversarial gate present")
        if not any(str(gate.get("judge", "") or "") in {DETERMINISTIC, EXTERNAL_HUMAN} for gate in gates):
            add("judge_robustness", f"bucket {bucket_name!r}: all gates are model-graded")

        for gate in gates:
            gate_name = str(gate.get("name", "") or "<unnamed_gate>")
            sut = str(gate.get("sut", "") or "")
            gold_source = str(gate.get("gold_source", "") or "")
            judge = str(gate.get("judge", "") or "")
            gate_runs = int(gate.get("runs_preregistered", 0) or 0)
            gate_policy = str(gate.get("report_policy", "") or "")
            if gate_runs < 1:
                add("no_cherry_picking", f"gate {gate_name!r}: runs_preregistered < 1")
            if gate_policy != REPORT_ALL:
                add("no_cherry_picking", f"gate {gate_name!r}: report_policy must be {REPORT_ALL!r}")
            if judge and judge == sut:
                add("no_circular_logic", f"gate {gate_name!r}: judge == sut ({sut!r})")
            if gold_source and gold_source == sut:
                add("no_circular_logic", f"gate {gate_name!r}: gold_source == sut ({sut!r})")
            if judge.startswith("model:") and not str(gate.get("model_pinned", "") or "").strip():
                add("no_hidden_fine_tuning", f"gate {gate_name!r}: model-graded but model_pinned missing")

    return {"passed": not violations, "violations": violations}

