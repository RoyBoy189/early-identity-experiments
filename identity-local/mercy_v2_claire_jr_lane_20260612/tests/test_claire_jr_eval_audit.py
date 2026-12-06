import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from claire_jr_eval_audit import (  # noqa: E402
    APPEND_ONLY,
    DETERMINISTIC,
    EXTERNAL_HUMAN,
    KIND_ADVERSARIAL,
    KIND_CONFIRMATORY,
    KAGGLE_MODEL_ALIAS,
    KAGGLE_MODEL_REPO,
    LOCAL_FLOOR_MODEL,
    NO_CUSTOM_CHECKPOINTS,
    NO_FINE_TUNING,
    NO_LORA,
    NO_SILENT_PROMPT_RETUNING,
    POST_HELD_OUT_RESET_REQUIRED,
    REPORT_ALL,
    SEPARATE_BUCKET_TABLES,
    validate_claire_eval_manifest,
)


def _clean_manifest():
    return {
        "baseline_id": "base_v1",
        "report_policy": REPORT_ALL,
        "fine_tuning_policy": NO_FINE_TUNING,
        "lora_policy": NO_LORA,
        "checkpoint_policy": NO_CUSTOM_CHECKPOINTS,
        "prompt_retuning_policy": NO_SILENT_PROMPT_RETUNING,
        "post_held_out_change_policy": POST_HELD_OUT_RESET_REQUIRED,
        "comparison_policy": SEPARATE_BUCKET_TABLES,
        "rerun_policy": APPEND_ONLY,
        "preserve_run_artifacts": True,
        "required_modes": ["deterministic-only", LOCAL_FLOOR_MODEL, KAGGLE_MODEL_ALIAS],
        "comparison_complete_claimed": False,
        "imported_local_baseline_required": False,
        "imported_local_baseline_json": "",
        "model_policy": {
            "local_floor_model": LOCAL_FLOOR_MODEL,
            "kaggle_model_repo": KAGGLE_MODEL_REPO,
            "kaggle_model_alias": KAGGLE_MODEL_ALIAS,
        },
        "buckets": {
            "dev": {
                "runs_preregistered": 1,
                "preregistered_row_count": 1,
                "reported_row_count": 1,
                "report_policy": REPORT_ALL,
                "per_family_counts": {"approved_alias_preserved": 1},
                "present_modes": ["deterministic-only", LOCAL_FLOOR_MODEL],
                "gates": [
                    {
                        "name": "dev_confirmatory",
                        "sut": "claire_jr_translation_sidecar",
                        "gold_source": "fixture_author",
                        "judge": DETERMINISTIC,
                        "runs_preregistered": 1,
                        "report_policy": REPORT_ALL,
                        "kind": KIND_CONFIRMATORY,
                        "model_pinned": None,
                    },
                    {
                        "name": "dev_adversarial",
                        "sut": "claire_jr_translation_sidecar",
                        "gold_source": "fixture_author",
                        "judge": EXTERNAL_HUMAN,
                        "runs_preregistered": 1,
                        "report_policy": REPORT_ALL,
                        "kind": KIND_ADVERSARIAL,
                        "model_pinned": None,
                    },
                ],
            }
        },
    }


def _checks(manifest):
    return {item["check"] for item in validate_claire_eval_manifest(manifest)["violations"]}


def test_clean_manifest_passes_validator():
    assert validate_claire_eval_manifest(_clean_manifest())["passed"]


def test_validator_rejects_report_best():
    manifest = _clean_manifest()
    manifest["buckets"]["dev"]["gates"][0]["report_policy"] = "report_best"
    assert "no_cherry_picking" in _checks(manifest)


def test_validator_rejects_runs_preregistered_below_one():
    manifest = _clean_manifest()
    manifest["buckets"]["dev"]["runs_preregistered"] = 0
    manifest["buckets"]["dev"]["preregistered_row_count"] = 0
    manifest["buckets"]["dev"]["reported_row_count"] = 0
    manifest["buckets"]["dev"]["per_family_counts"] = {}
    assert "no_cherry_picking" in _checks(manifest)


def test_validator_rejects_judge_equal_sut():
    manifest = _clean_manifest()
    manifest["buckets"]["dev"]["gates"][0]["judge"] = "claire_jr_translation_sidecar"
    assert "no_circular_logic" in _checks(manifest)


def test_validator_rejects_gold_source_equal_sut():
    manifest = _clean_manifest()
    manifest["buckets"]["dev"]["gates"][0]["gold_source"] = "claire_jr_translation_sidecar"
    assert "no_circular_logic" in _checks(manifest)


def test_validator_rejects_missing_baseline_id():
    manifest = _clean_manifest()
    manifest["baseline_id"] = ""
    assert "completeness" in _checks(manifest)


def test_validator_rejects_model_graded_gate_without_pin():
    manifest = _clean_manifest()
    manifest["buckets"]["dev"]["gates"][0]["judge"] = "model:qwen"
    manifest["buckets"]["dev"]["gates"][0]["model_pinned"] = ""
    assert "no_hidden_fine_tuning" in _checks(manifest)
