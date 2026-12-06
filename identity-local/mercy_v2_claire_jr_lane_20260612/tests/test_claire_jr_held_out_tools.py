import copy
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from claire_jr_translation_bakeoff_lib import (  # noqa: E402
    DETERMINISTIC_MODE,
    FLOOR_MODEL,
    build_bakeoff_payload,
    deterministic_runner,
    evaluate_mode,
)
from claire_jr_translation_corpus import (  # noqa: E402
    BUCKET_ALL,
    BUCKET_DEV,
    BUCKET_HELD_OUT,
    HELD_OUT_TARGET_BY_FAMILY,
    compute_held_out_row_sha256,
    fixtures_by_bucket,
    iter_fixtures,
    load_held_out_fixtures,
)
from run_claire_jr_held_out_preflight import _preflight_report  # noqa: E402
from sign_claire_jr_held_out_rows import main as sign_main  # noqa: E402


def _baseline_json(tmp_path: Path) -> Path:
    bucket_map = fixtures_by_bucket(BUCKET_ALL)
    mode_results = {}
    for bucket_name, fixtures in bucket_map.items():
        mode_results[bucket_name] = {
            DETERMINISTIC_MODE: evaluate_mode(DETERMINISTIC_MODE, fixtures, runner_fn=deterministic_runner),
            FLOOR_MODEL: evaluate_mode(FLOOR_MODEL, fixtures, runner_fn=deterministic_runner),
        }
    payload = build_bakeoff_payload(
        bucket=BUCKET_ALL,
        fixtures_by_bucket_map=bucket_map,
        mode_results_by_bucket=mode_results,
        runtime={"source": "local"},
        source="local",
    )
    path = tmp_path / "baseline.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _unsigned_held_out_rows():
    by_family = {fixture.family: fixture for fixture in iter_fixtures(BUCKET_DEV)}
    rows = []
    for family, count in sorted(HELD_OUT_TARGET_BY_FAMILY.items()):
        base = by_family[family].as_dict()
        for index in range(count):
            row = copy.deepcopy(base)
            row["fixture_id"] = f"held_out_{family}_{index + 1}"
            row["bucket"] = BUCKET_HELD_OUT
            row["gold_source"] = "independent_fixture_author"
            row["authorship"] = {
                "author": "Independent Author",
                "author_role": "independent_fixture_author",
                "signed_off_by": "Independent Reviewer",
                "signed_off_at_utc": "2026-06-12T00:00:00Z",
                "authoring_lane": "blind_author_lane",
                "sut_lane": "claire_jr_translation_sidecar",
                "source_manifest_sha256": "b" * 64,
                "fixture_row_sha256": "",
                "blind_authoring": True,
                "independent_from_sut": True,
                "runner_frozen_before_authoring": True,
                "gold_not_authored_by_sut": True,
                "gold_not_judged_by_sut": True,
            }
            rows.append(row)
    return rows


def test_sign_script_stamps_fixture_row_sha256(tmp_path):
    unsigned_path = tmp_path / "held_out.unsigned.jsonl"
    signed_path = tmp_path / "held_out.jsonl"
    rows = _unsigned_held_out_rows()
    unsigned_path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")

    exit_code = sign_main(["--input", str(unsigned_path), "--output", str(signed_path)])
    assert exit_code == 0

    loaded_rows = [json.loads(line) for line in signed_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert loaded_rows
    assert all(row["authorship"]["fixture_row_sha256"] == compute_held_out_row_sha256(row) for row in loaded_rows)
    assert len(load_held_out_fixtures(signed_path)) == 18


def test_preflight_report_passes_for_signed_blind_file(tmp_path):
    unsigned_path = tmp_path / "held_out.unsigned.jsonl"
    signed_path = tmp_path / "held_out.jsonl"
    unsigned_path.write_text(
        "\n".join(json.dumps(row) for row in _unsigned_held_out_rows()) + "\n",
        encoding="utf-8",
    )
    sign_main(["--input", str(unsigned_path), "--output", str(signed_path)])
    report = _preflight_report(signed_path, _baseline_json(tmp_path))
    assert report["passed"] is True
    assert report["row_count"] == 18
    assert report["family_counts"] == dict(sorted(HELD_OUT_TARGET_BY_FAMILY.items()))


def test_preflight_report_rejects_family_count_mismatch(tmp_path):
    unsigned_path = tmp_path / "held_out.unsigned.jsonl"
    signed_path = tmp_path / "held_out.jsonl"
    rows = _unsigned_held_out_rows()[:-1]
    unsigned_path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
    sign_main(["--input", str(unsigned_path), "--output", str(signed_path)])
    report = _preflight_report(signed_path, _baseline_json(tmp_path))
    assert report["passed"] is False
    assert any("held_out_row_count_mismatch" in item for item in report["violations"])
