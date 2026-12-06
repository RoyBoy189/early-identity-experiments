import copy
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from claire_jr_eval_audit import validate_claire_eval_manifest  # noqa: E402
from claire_jr_translation_bakeoff_lib import (  # noqa: E402
    CANDIDATE_MODEL,
    DETERMINISTIC_MODE,
    FLOOR_MODEL,
    build_bucket_report,
    build_bakeoff_payload,
    deterministic_runner,
    evaluate_mode,
)
from claire_jr_translation_corpus import BUCKET_DEV, BUCKET_SHADOW_REVIEWED, iter_fixtures  # noqa: E402


def _bucket_map():
    fixtures = iter_fixtures(BUCKET_DEV)
    return {BUCKET_DEV: fixtures}


def _three_mode_results():
    fixtures = iter_fixtures(BUCKET_DEV)
    return {
        BUCKET_DEV: {
            DETERMINISTIC_MODE: evaluate_mode(DETERMINISTIC_MODE, fixtures, runner_fn=deterministic_runner),
            FLOOR_MODEL: evaluate_mode(FLOOR_MODEL, fixtures, runner_fn=deterministic_runner),
            CANDIDATE_MODEL: evaluate_mode(CANDIDATE_MODEL, fixtures, runner_fn=deterministic_runner),
        }
    }


def test_local_payload_reports_incomplete_comparison_until_three_modes_exist():
    fixtures = iter_fixtures(BUCKET_DEV)
    payload = build_bakeoff_payload(
        bucket=BUCKET_DEV,
        fixtures_by_bucket_map={BUCKET_DEV: fixtures},
        mode_results_by_bucket={
            BUCKET_DEV: {
                DETERMINISTIC_MODE: evaluate_mode(DETERMINISTIC_MODE, fixtures, runner_fn=deterministic_runner),
                FLOOR_MODEL: evaluate_mode(FLOOR_MODEL, fixtures, runner_fn=deterministic_runner),
            }
        },
        runtime={"source": "local"},
        source="local",
    )
    assert payload["comparison_complete"] is False
    assert payload["missing_modes"] == [CANDIDATE_MODEL]
    assert payload["audit_result"]["passed"] is True


def test_audit_rejects_reported_row_count_mismatch():
    payload = build_bakeoff_payload(
        bucket=BUCKET_DEV,
        fixtures_by_bucket_map=_bucket_map(),
        mode_results_by_bucket=_three_mode_results(),
        runtime={"source": "kaggle"},
        source="kaggle",
        imported_local_baseline_json="baseline.json",
    )
    manifest = copy.deepcopy(payload["audit_manifest"])
    manifest["buckets"][BUCKET_DEV]["reported_row_count"] -= 1
    audit = validate_claire_eval_manifest(manifest)
    assert audit["passed"] is False
    assert any(item["check"] == "no_cherry_picking" for item in audit["violations"])


def test_audit_rejects_comparison_complete_without_all_three_modes():
    payload = build_bakeoff_payload(
        bucket=BUCKET_DEV,
        fixtures_by_bucket_map=_bucket_map(),
        mode_results_by_bucket={
            BUCKET_DEV: {
                DETERMINISTIC_MODE: _three_mode_results()[BUCKET_DEV][DETERMINISTIC_MODE],
                FLOOR_MODEL: _three_mode_results()[BUCKET_DEV][FLOOR_MODEL],
            }
        },
        runtime={"source": "local"},
        source="local",
    )
    manifest = copy.deepcopy(payload["audit_manifest"])
    manifest["comparison_complete_claimed"] = True
    audit = validate_claire_eval_manifest(manifest)
    assert audit["passed"] is False
    assert any(item["check"] == "comparison_integrity" for item in audit["violations"])


def test_kaggle_payload_requires_imported_local_baseline_reference():
    payload = build_bakeoff_payload(
        bucket=BUCKET_DEV,
        fixtures_by_bucket_map=_bucket_map(),
        mode_results_by_bucket=_three_mode_results(),
        runtime={"source": "kaggle"},
        source="kaggle",
        imported_local_baseline_json="",
    )
    assert payload["audit_result"]["passed"] is False
    assert any(item["check"] == "comparison_integrity" for item in payload["audit_result"]["violations"])


def test_supplemental_bucket_reports_do_not_change_selected_bucket_aggregates():
    fixtures = iter_fixtures(BUCKET_DEV)
    shadow_fixtures = iter_fixtures(BUCKET_SHADOW_REVIEWED)
    payload = build_bakeoff_payload(
        bucket=BUCKET_DEV,
        fixtures_by_bucket_map={BUCKET_DEV: fixtures},
        mode_results_by_bucket=_three_mode_results(),
        runtime={"source": "local"},
        source="local",
        supplemental_bucket_reports={
            BUCKET_SHADOW_REVIEWED: build_bucket_report(
                BUCKET_SHADOW_REVIEWED,
                shadow_fixtures,
                {
                    DETERMINISTIC_MODE: evaluate_mode(DETERMINISTIC_MODE, shadow_fixtures, runner_fn=deterministic_runner),
                    FLOOR_MODEL: evaluate_mode(FLOOR_MODEL, shadow_fixtures, runner_fn=deterministic_runner),
                    CANDIDATE_MODEL: evaluate_mode(CANDIDATE_MODEL, shadow_fixtures, runner_fn=deterministic_runner),
                },
            )
        },
    )
    assert payload["selected_buckets"] == [BUCKET_DEV]
    assert sorted(payload["bucket_reports"]) == [BUCKET_DEV, BUCKET_SHADOW_REVIEWED]
    assert payload["reported_row_count"] == len(fixtures)
    assert payload["audit_result"]["passed"] is True


def test_supplemental_bucket_reports_can_be_partial_without_breaking_comparison_integrity():
    fixtures = iter_fixtures(BUCKET_DEV)
    shadow_fixtures = iter_fixtures(BUCKET_SHADOW_REVIEWED)
    payload = build_bakeoff_payload(
        bucket=BUCKET_DEV,
        fixtures_by_bucket_map={BUCKET_DEV: fixtures},
        mode_results_by_bucket=_three_mode_results(),
        runtime={"source": "kaggle"},
        source="kaggle",
        imported_local_baseline_json="baseline.json",
        supplemental_bucket_reports={
            BUCKET_SHADOW_REVIEWED: build_bucket_report(
                BUCKET_SHADOW_REVIEWED,
                shadow_fixtures,
                {
                    DETERMINISTIC_MODE: evaluate_mode(DETERMINISTIC_MODE, shadow_fixtures, runner_fn=deterministic_runner),
                    FLOOR_MODEL: evaluate_mode(FLOOR_MODEL, shadow_fixtures, runner_fn=deterministic_runner),
                },
            )
        },
    )
    assert payload["comparison_complete"] is True
    assert payload["audit_result"]["passed"] is True
